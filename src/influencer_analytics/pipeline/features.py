"""Feature engineering for reach-prediction model."""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
import structlog
from sklearn.preprocessing import LabelEncoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from influencer_analytics.db.models import (
    Account,
    EngagementSnapshot,
    Post,
    PostAnalysis,
)

logger = structlog.get_logger()


def build_feature_matrix(
    session: Session, min_snapshots: int = 2
) -> pd.DataFrame:
    """Build a feature matrix for the reach-prediction model.

    Only includes posts with >= *min_snapshots* in EngagementSnapshot.
    Returns a DataFrame with features (X) and target (y) columns.
    """
    # Find posts with enough snapshots
    snapshot_count_stmt = (
        select(
            EngagementSnapshot.post_id,
            func.count(EngagementSnapshot.id).label("snap_cnt"),
        )
        .group_by(EngagementSnapshot.post_id)
        .having(func.count(EngagementSnapshot.id) >= min_snapshots)
        .subquery()
    )

    stmt = (
        select(Post, PostAnalysis, Account)
        .join(PostAnalysis, Post.id == PostAnalysis.post_id)
        .join(Account, Post.account_id == Account.id)
        .join(snapshot_count_stmt, Post.id == snapshot_count_stmt.c.post_id)
    )
    results = session.execute(stmt).all()

    if not results:
        logger.warning("feature_matrix_empty", reason="no posts with enough snapshots")
        return pd.DataFrame()

    # Pre-fetch all snapshots keyed by post_id
    post_ids = [post.id for post, _, _ in results]
    snapshot_stmt = (
        select(EngagementSnapshot)
        .where(EngagementSnapshot.post_id.in_(post_ids))
        .order_by(EngagementSnapshot.snapshot_at)
    )
    all_snapshots = session.execute(snapshot_stmt).scalars().all()

    snapshots_by_post: dict[str, list[EngagementSnapshot]] = {}
    for snap in all_snapshots:
        snapshots_by_post.setdefault(str(snap.post_id), []).append(snap)

    rows: list[dict] = []
    for post, analysis, account in results:
        row = _extract_row(post, analysis, account, snapshots_by_post.get(str(post.id), []))
        if row is not None:
            rows.append(row)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    # Encode content_category
    if "content_category" in df.columns:
        le = LabelEncoder()
        mask = df["content_category"].notna()
        if mask.any():
            df.loc[mask, "content_category_enc"] = le.fit_transform(
                df.loc[mask, "content_category"]
            )
        df["content_category_enc"] = df.get("content_category_enc", 0).fillna(0).astype(int)
        df = df.drop(columns=["content_category"])

    logger.info("feature_matrix_built", n_rows=len(df))
    return df


def _find_nearest_snapshot(
    snapshots: list[EngagementSnapshot],
    posted_at,
    delta: timedelta,
) -> EngagementSnapshot | None:
    """Find the snapshot closest to posted_at + delta."""
    target = posted_at + delta
    best: EngagementSnapshot | None = None
    best_diff = float("inf")
    for snap in snapshots:
        snap_at = snap.snapshot_at
        if snap_at.tzinfo is None:
            from datetime import timezone
            snap_at = snap_at.replace(tzinfo=timezone.utc)
        target_aware = target
        if target_aware.tzinfo is None:
            from datetime import timezone
            target_aware = target_aware.replace(tzinfo=timezone.utc)
        diff = abs((snap_at - target_aware).total_seconds())
        if diff < best_diff:
            best_diff = diff
            best = snap
    return best


def _extract_row(
    post: Post,
    analysis: PostAnalysis,
    account: Account,
    snapshots: list[EngagementSnapshot],
) -> dict | None:
    """Extract a single feature row from a post + analysis + snapshots."""
    posted_at = post.posted_at
    platform_meta = post.platform_metadata or {}
    topics = analysis.topics or {}

    # Velocity features from snapshots
    snap_1h = _find_nearest_snapshot(snapshots, posted_at, timedelta(hours=1))
    snap_6h = _find_nearest_snapshot(snapshots, posted_at, timedelta(hours=6))
    snap_72h = _find_nearest_snapshot(snapshots, posted_at, timedelta(hours=72))

    velocity_1h = (snap_1h.view_count or 0) if snap_1h else 0
    velocity_6h = (snap_6h.view_count or 0) if snap_6h else 0
    velocity_ratio = velocity_6h / (velocity_1h + 1)

    # Target: views at ~72h (fallback to current Post.view_count)
    target_views_72h = (snap_72h.view_count or 0) if snap_72h else (post.view_count or 0)

    follower_count = account.follower_count or 0
    likes = post.like_count or 0
    comments = post.comment_count or 0
    shares = post.share_count or 0

    return {
        "posted_at": posted_at,
        "velocity_1h": velocity_1h,
        "velocity_6h": velocity_6h,
        "velocity_ratio": velocity_ratio,
        "save_rate": (post.save_count or 0) / (( post.view_count or 0) + 1),
        "engagement_norm": (likes + comments + shares) / (follower_count + 1),
        "sound_trending_score": topics.get("sound_trending_score", 0.0),
        "publish_hour": posted_at.hour,
        "day_of_week": posted_at.weekday(),
        "hashtag_count": len(post.hashtags) if post.hashtags else 0,
        "caption_length": analysis.caption_length or 0,
        "cta_detected": int(analysis.cta_detected or False),
        "duration_seconds": post.duration_seconds or 0,
        "content_category": analysis.content_category,
        "is_duet": int(platform_meta.get("is_duet", False)),
        "video_ratio": platform_meta.get("video_ratio", 0.0),
        "target_views_72h": target_views_72h,
    }


def train_reach_model(session: Session) -> dict:
    """Train a LightGBM reach-prediction model.

    Returns metrics dict with mae, mape, r2, n_train, n_test.
    """
    import joblib
    import lightgbm as lgb
    from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score

    from influencer_analytics.storage import get_storage_backend

    df = build_feature_matrix(session)
    if df.empty:
        return {"error": "No data available for training"}

    # Temporal split (NOT random)
    cutoff = df["posted_at"].quantile(0.8)
    train = df[df["posted_at"] < cutoff].copy()
    test = df[df["posted_at"] >= cutoff].copy()

    if train.empty or test.empty:
        return {"error": "Not enough data for train/test split"}

    feature_cols = [
        "velocity_1h", "velocity_6h", "velocity_ratio",
        "save_rate", "engagement_norm", "sound_trending_score",
        "publish_hour", "day_of_week", "hashtag_count",
        "caption_length", "cta_detected", "duration_seconds",
        "is_duet", "video_ratio",
    ]
    if "content_category_enc" in df.columns:
        feature_cols.append("content_category_enc")

    target_col = "target_views_72h"

    X_train = train[feature_cols].astype(float)
    y_train = np.log1p(train[target_col].astype(float))
    X_test = test[feature_cols].astype(float)
    y_test_raw = test[target_col].astype(float)
    y_test_log = np.log1p(y_test_raw)

    model = lgb.LGBMRegressor(
        n_estimators=500,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=10,
        random_state=42,
        verbose=-1,
    )
    model.fit(X_train, y_train)

    # Predict in log-space, then invert
    y_pred_log = model.predict(X_test)
    y_pred = np.expm1(y_pred_log)

    mae = float(mean_absolute_error(y_test_raw, y_pred))
    mape = float(mean_absolute_percentage_error(y_test_raw + 1, y_pred + 1))
    r2 = float(r2_score(y_test_raw, y_pred))

    # Feature importance top-10
    importance = dict(zip(feature_cols, model.feature_importances_.tolist()))
    top_10 = dict(sorted(importance.items(), key=lambda x: -x[1])[:10])
    logger.info("reach_model_feature_importance", top_10=top_10)

    # Save model via StorageBackend
    storage = get_storage_backend()
    model_data = {"model": model, "features": feature_cols}
    storage.upload_model(model_data, "reach_model.joblib")

    metrics = {
        "mae": mae,
        "mape": mape,
        "r2": r2,
        "n_train": len(train),
        "n_test": len(test),
    }
    logger.info("reach_model_trained", **metrics)
    return metrics
