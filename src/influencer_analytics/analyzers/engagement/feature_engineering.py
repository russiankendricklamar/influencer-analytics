import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from influencer_analytics.db.models import Account, Post, PostAnalysis


class FeatureEngineer:
    def build_feature_matrix(self, session: Session) -> pd.DataFrame:
        from sqlalchemy import select

        stmt = (
            select(Post, PostAnalysis, Account)
            .join(PostAnalysis, Post.id == PostAnalysis.post_id)
            .join(Account, Post.account_id == Account.id)
            .where(Post.engagement_rate.isnot(None))
        )

        results = session.execute(stmt).all()

        rows = []
        for post, analysis, account in results:
            row = self._extract_features(post, analysis, account)
            if row is not None:
                rows.append(row)

        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows)
        df = self._encode_categoricals(df)
        return df

    @staticmethod
    def _extract_features(post: Post, analysis: PostAnalysis, account: Account) -> dict | None:
        if post.engagement_rate is None:
            return None

        posted_at = post.posted_at
        hashtag_count = len(post.hashtags) if post.hashtags else 0
        mention_count = len(post.mentions) if post.mentions else 0

        return {
            # Caption features
            "caption_length": analysis.caption_length or 0,
            "hashtag_count": hashtag_count,
            "mention_count": mention_count,
            "emoji_count": analysis.emoji_count or 0,
            "question_count": analysis.question_count or 0,
            "cta_present": int(analysis.cta_detected or False),
            # Sentiment
            "sentiment_score": analysis.sentiment_score or 0.0,
            # Temporal
            "hour_of_day": posted_at.hour,
            "day_of_week": posted_at.weekday(),
            "is_weekend": int(posted_at.weekday() >= 5),
            # Content
            "post_type": post.post_type or "unknown",
            "has_video": int(post.post_type in ("video", "reel")),
            "duration_seconds": post.duration_seconds or 0,
            # Account
            "follower_count_log": float(np.log1p(account.follower_count or 0)),
            "platform": account.platform,
            # Target
            "engagement_rate": post.engagement_rate,
        }

    @staticmethod
    def _encode_categoricals(df: pd.DataFrame) -> pd.DataFrame:
        categorical_cols = ["post_type", "platform"]
        for col in categorical_cols:
            if col in df.columns:
                dummies = pd.get_dummies(df[col], prefix=col, drop_first=True)
                df = pd.concat([df.drop(columns=[col]), dummies], axis=1)
        return df
