from collections import defaultdict

import numpy as np
import pandas as pd
import structlog
from sklearn.decomposition import PCA
from sqlalchemy import select
from sqlalchemy.orm import Session

from influencer_analytics.db.models import Account, Post, PostAnalysis

logger = structlog.get_logger()

# Follower tier boundaries
FOLLOWER_TIERS = [
    (1_000, "nano"),
    (10_000, "micro"),
    (100_000, "mid"),
    (1_000_000, "macro"),
]
DEFAULT_TIER = "mega"


def _follower_tier(count: int) -> str:
    for threshold, tier in FOLLOWER_TIERS:
        if count < threshold:
            return tier
    return DEFAULT_TIER


def _time_category(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "night"


def _parse_brightness(dominant_colors: dict | list | None) -> dict:
    """Extract visual features from dominant_colors JSONB.

    Handles both list-of-dicts [{hex, pct, r, g, b}, ...] and
    dict format {colors: [...], ...}.
    """
    result = {
        "brightness": 0.5,
        "is_dark": 0,
        "color_variety": 0,
        "dominant_color_pct": 0.0,
    }
    if not dominant_colors:
        return result

    colors = dominant_colors
    if isinstance(dominant_colors, dict):
        colors = dominant_colors.get("colors", [])
    if not isinstance(colors, list) or not colors:
        return result

    result["color_variety"] = len(colors)

    first = colors[0]
    result["dominant_color_pct"] = float(first.get("pct", first.get("percentage", 0.0)))

    r_vals, g_vals, b_vals, weights = [], [], [], []
    for c in colors:
        r = float(c.get("r", 0))
        g = float(c.get("g", 0))
        b = float(c.get("b", 0))
        w = float(c.get("pct", c.get("percentage", 1.0 / len(colors))))
        r_vals.append(r)
        g_vals.append(g)
        b_vals.append(b)
        weights.append(w)

    total_w = sum(weights) or 1.0
    avg_brightness = sum(
        (0.299 * r + 0.587 * g + 0.114 * b) * w
        for r, g, b, w in zip(r_vals, g_vals, b_vals, weights)
    ) / (total_w * 255.0)

    result["brightness"] = float(np.clip(avg_brightness, 0.0, 1.0))
    result["is_dark"] = int(avg_brightness < 0.4)
    return result


class FeatureEngineer:
    def __init__(self) -> None:
        self._pca: PCA | None = None

    def build_feature_matrix(
        self, session: Session,
    ) -> tuple[pd.DataFrame, "PCA | None"]:
        """Build enriched feature matrix.

        Returns (DataFrame, fitted PCA object or None).
        The DataFrame includes a '_platform_raw' metadata column that is NOT
        a feature — callers should drop it before training but may use it for
        per-platform splitting.
        """
        stmt = (
            select(Post, PostAnalysis, Account)
            .join(PostAnalysis, Post.id == PostAnalysis.post_id)
            .join(Account, Post.account_id == Account.id)
            .where(Post.engagement_rate.isnot(None))
        )
        results = session.execute(stmt).all()

        if not results:
            return pd.DataFrame(), None

        # Pre-compute account-level aggregates (leave-one-out safe)
        account_stats = self._compute_account_aggregates(results)

        rows = []
        embeddings = []
        embedding_indices = []

        for post, analysis, account in results:
            row = self._extract_features(post, analysis, account, account_stats)
            if row is not None:
                rows.append(row)

                # Collect CLIP embeddings separately
                if analysis.image_embedding is not None:
                    try:
                        emb = np.frombuffer(analysis.image_embedding, dtype=np.float32)
                        if emb.shape[0] == 512:
                            embeddings.append(emb)
                            embedding_indices.append(len(rows) - 1)
                    except Exception as e:
                        logger.debug("clip_embedding_parse_failed", error=str(e))

        if not rows:
            return pd.DataFrame(), None

        df = pd.DataFrame(rows)

        # Preserve raw platform for per-platform splitting (not a feature)
        df["_platform_raw"] = df["platform"]

        # CLIP PCA embeddings
        pca = self._add_clip_features(df, embeddings, embedding_indices)

        # One-hot encode categoricals
        df = self._encode_categoricals(df)

        logger.info(
            "engagement_feature_matrix_built",
            n_rows=len(df),
            n_features=len([c for c in df.columns if c != "engagement_rate"]),
        )
        return df, pca

    @staticmethod
    def _compute_account_aggregates(
        results: list,
    ) -> dict:
        """Compute per-account aggregates for leave-one-out encoding.

        Returns dict[account_id] = {sum_er, count, min_posted_at, max_posted_at}.
        """
        stats: dict = defaultdict(lambda: {"sum_er": 0.0, "count": 0, "posts_dates": []})
        for post, _analysis, account in results:
            aid = str(account.id)
            er = post.engagement_rate
            if er is not None:
                stats[aid]["sum_er"] += er
                stats[aid]["count"] += 1
            if post.posted_at:
                stats[aid]["posts_dates"].append(post.posted_at)
        return dict(stats)

    @staticmethod
    def _extract_features(
        post: Post,
        analysis: PostAnalysis,
        account: Account,
        account_stats: dict,
    ) -> dict | None:
        if post.engagement_rate is None:
            return None

        posted_at = post.posted_at
        platform_meta = post.platform_metadata or {}
        topics = analysis.topics or {}
        follower_count = account.follower_count or 0
        following_count = account.following_count or 0
        post_count = account.post_count or 0
        caption = post.caption or ""
        hashtags = post.hashtags or []

        # --- Caption features ---
        hashtag_count = len(hashtags)
        mention_count = len(post.mentions) if post.mentions else 0
        words = caption.split()
        word_count = len(words)
        hashtag_density = hashtag_count / (word_count + 1)

        # --- Account features ---
        follower_count_log = float(np.log1p(follower_count))
        following_count_log = float(np.log1p(following_count))
        follower_following_ratio = float(np.log1p(follower_count / (following_count + 1)))
        post_count_log = float(np.log1p(post_count))
        account_type_own = int(account.account_type == "own")
        follower_tier = _follower_tier(follower_count)

        # --- Account aggregates (leave-one-out) ---
        aid = str(account.id)
        acct = account_stats.get(aid, {"sum_er": 0.0, "count": 0, "posts_dates": []})
        loo_count = acct["count"] - 1
        if loo_count > 0:
            loo_sum = acct["sum_er"] - (post.engagement_rate or 0.0)
            account_avg_er = loo_sum / loo_count
        else:
            account_avg_er = 0.0

        # Posting frequency (posts per week)
        dates = acct.get("posts_dates", [])
        if len(dates) >= 2:
            date_range = (max(dates) - min(dates)).total_seconds() / 86400
            posting_frequency = (len(dates) / (date_range + 1)) * 7
        else:
            posting_frequency = 0.0

        # --- Temporal features ---
        hour = posted_at.hour
        time_cat = _time_category(hour)

        # --- Platform metadata ---
        is_duet = int(platform_meta.get("is_duet", False))
        video_ratio = float(platform_meta.get("video_ratio", 0.0))

        # --- Engagement sub-metrics ---
        view_count = post.view_count or 0
        save_count = post.save_count or 0
        save_rate = save_count / (view_count + 1)

        # --- Sound trending ---
        sound_trending_score = float(topics.get("sound_trending_score", 0.0))

        # --- Visual features ---
        visual_feats = _parse_brightness(analysis.dominant_colors)

        return {
            # Caption
            "caption_length": analysis.caption_length or 0,
            "word_count": word_count,
            "hashtag_count": hashtag_count,
            "hashtag_density": hashtag_density,
            "mention_count": mention_count,
            "emoji_count": analysis.emoji_count or 0,
            "question_count": analysis.question_count or 0,
            "cta_present": int(analysis.cta_detected or False),
            # Sentiment
            "sentiment_score": analysis.sentiment_score or 0.0,
            # Temporal
            "hour_of_day": hour,
            "day_of_week": posted_at.weekday(),
            "is_weekend": int(posted_at.weekday() >= 5),
            "month": posted_at.month,
            # Content
            "post_type": post.post_type or "unknown",
            "has_video": int(post.post_type in ("video", "reel")),
            "duration_seconds": post.duration_seconds or 0,
            # Platform metadata
            "is_duet": is_duet,
            "video_ratio": video_ratio,
            "save_rate": save_rate,
            "sound_trending_score": sound_trending_score,
            # Account
            "follower_count_log": follower_count_log,
            "following_count_log": following_count_log,
            "follower_following_ratio": follower_following_ratio,
            "post_count_log": post_count_log,
            "account_type_own": account_type_own,
            "account_avg_er": account_avg_er,
            "posting_frequency": posting_frequency,
            "platform": account.platform,
            # Visual
            "brightness": visual_feats["brightness"],
            "is_dark": visual_feats["is_dark"],
            "color_variety": visual_feats["color_variety"],
            "dominant_color_pct": visual_feats["dominant_color_pct"],
            # Categoricals (will be one-hot encoded)
            "content_category": analysis.content_category or "unknown",
            "visual_style": analysis.visual_style or "unknown",
            "follower_tier": follower_tier,
            "time_category": time_cat,
            # Target
            "engagement_rate": post.engagement_rate,
        }

    def _add_clip_features(
        self,
        df: pd.DataFrame,
        embeddings: list[np.ndarray],
        embedding_indices: list[int],
    ) -> PCA | None:
        """Add PCA-reduced CLIP embedding features to DataFrame."""
        n_components = 20

        # has_embedding flag for all rows
        df["has_embedding"] = 0

        min_samples = n_components * 10
        if len(embeddings) < min_samples:
            # Not enough embeddings for stable PCA
            for i in range(n_components):
                df[f"clip_pc_{i}"] = 0.0
            logger.info(
                "clip_pca_skipped",
                n_embeddings=len(embeddings),
                min_required=min_samples,
            )
            return None

        emb_matrix = np.vstack(embeddings)

        # Fit PCA on available embeddings only
        pca = PCA(n_components=n_components, random_state=42)
        pca_result = pca.fit_transform(emb_matrix)

        # Initialize columns with zeros
        for i in range(n_components):
            df[f"clip_pc_{i}"] = 0.0

        # Fill in PCA values for rows that have embeddings
        for emb_idx, row_idx in enumerate(embedding_indices):
            df.at[row_idx, "has_embedding"] = 1
            for i in range(n_components):
                df.at[row_idx, f"clip_pc_{i}"] = float(pca_result[emb_idx, i])

        self._pca = pca
        logger.info(
            "clip_pca_applied",
            n_embeddings=len(embeddings),
            explained_variance=float(sum(pca.explained_variance_ratio_)),
        )
        return pca

    @staticmethod
    def _encode_categoricals(df: pd.DataFrame) -> pd.DataFrame:
        categorical_cols = [
            "post_type",
            "platform",
            "content_category",
            "visual_style",
            "follower_tier",
            "time_category",
        ]
        for col in categorical_cols:
            if col in df.columns:
                dummies = pd.get_dummies(df[col], prefix=col, drop_first=True)
                df = pd.concat([df.drop(columns=[col]), dummies], axis=1)
        return df
