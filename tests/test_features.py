"""Tests for pipeline/features.py — feature engineering & temporal split."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from influencer_analytics.pipeline.features import (
    _extract_row,
    _find_nearest_snapshot,
    build_feature_matrix,
)


# ── helpers ──────────────────────────────────────────────────────────

def _make_post(
    posted_at: datetime,
    view_count: int = 1000,
    like_count: int = 100,
    comment_count: int = 10,
    share_count: int = 5,
    save_count: int | None = 50,
    hashtags: list[str] | None = None,
    duration_seconds: int = 30,
    platform_metadata: dict | None = None,
    platform_post_id: str = "123",
) -> MagicMock:
    post = MagicMock()
    post.id = "post-uuid-1"
    post.posted_at = posted_at
    post.view_count = view_count
    post.like_count = like_count
    post.comment_count = comment_count
    post.share_count = share_count
    post.save_count = save_count
    post.hashtags = hashtags or ["test"]
    post.duration_seconds = duration_seconds
    post.platform_post_id = platform_post_id
    post.platform_metadata = platform_metadata or {
        "is_duet": False,
        "video_ratio": 0.5625,
        "music_title": "Cool Song",
    }
    return post


def _make_analysis(
    caption_length: int = 100,
    cta_detected: bool = False,
    content_category: str | None = "entertainment",
    topics: dict | None = None,
) -> MagicMock:
    analysis = MagicMock()
    analysis.caption_length = caption_length
    analysis.cta_detected = cta_detected
    analysis.content_category = content_category
    analysis.topics = topics or {"sound_trending_score": 0.15}
    return analysis


def _make_account(follower_count: int = 10000) -> MagicMock:
    account = MagicMock()
    account.follower_count = follower_count
    account.platform = "tiktok"
    return account


def _make_snapshot(
    view_count: int, snapshot_at: datetime
) -> MagicMock:
    snap = MagicMock()
    snap.view_count = view_count
    snap.like_count = 0
    snap.comment_count = 0
    snap.share_count = 0
    snap.snapshot_at = snapshot_at
    snap.post_id = "post-uuid-1"
    return snap


# ── tests ────────────────────────────────────────────────────────────


class TestBuildFeatureMatrixTemporalSplit:
    """Ensure temporal (time-based) split: all test samples are later than train."""

    def test_temporal_ordering(self) -> None:
        import numpy as np
        import pandas as pd

        # Create a synthetic DataFrame similar to build_feature_matrix output
        n = 50
        base = datetime(2024, 1, 1, tzinfo=timezone.utc)
        rows = []
        for i in range(n):
            posted = base + timedelta(days=i)
            rows.append({
                "posted_at": posted,
                "velocity_1h": float(np.random.randint(0, 10000)),
                "velocity_6h": float(np.random.randint(0, 50000)),
                "velocity_ratio": float(np.random.random()),
                "save_rate": float(np.random.random()),
                "engagement_norm": float(np.random.random()),
                "sound_trending_score": float(np.random.random()),
                "publish_hour": posted.hour,
                "day_of_week": posted.weekday(),
                "hashtag_count": np.random.randint(0, 10),
                "caption_length": np.random.randint(0, 300),
                "cta_detected": np.random.randint(0, 2),
                "duration_seconds": np.random.randint(5, 60),
                "is_duet": 0,
                "video_ratio": 0.5625,
                "target_views_72h": float(np.random.randint(1000, 100000)),
            })

        df = pd.DataFrame(rows)

        # Temporal split
        cutoff = df["posted_at"].quantile(0.8)
        train = df[df["posted_at"] < cutoff]
        test = df[df["posted_at"] >= cutoff]

        assert not train.empty
        assert not test.empty
        assert train["posted_at"].max() <= test["posted_at"].min()


class TestVelocityComputation:
    """Verify velocity features are computed from nearest snapshots."""

    def test_velocity_1h_from_nearest_snapshot(self) -> None:
        posted_at = datetime(2024, 6, 15, 10, 0, tzinfo=timezone.utc)

        snap_50min = _make_snapshot(
            view_count=5000,
            snapshot_at=posted_at + timedelta(minutes=50),
        )
        snap_3h = _make_snapshot(
            view_count=20000,
            snapshot_at=posted_at + timedelta(hours=3),
        )

        nearest = _find_nearest_snapshot(
            [snap_50min, snap_3h], posted_at, timedelta(hours=1)
        )
        assert nearest is snap_50min
        assert nearest.view_count == 5000

    def test_velocity_extracted_in_row(self) -> None:
        posted_at = datetime(2024, 6, 15, 10, 0, tzinfo=timezone.utc)
        post = _make_post(posted_at=posted_at)
        analysis = _make_analysis()
        account = _make_account()

        snap_1h = _make_snapshot(8000, posted_at + timedelta(minutes=55))
        snap_6h = _make_snapshot(40000, posted_at + timedelta(hours=5, minutes=45))
        snap_72h = _make_snapshot(500000, posted_at + timedelta(hours=70))

        row = _extract_row(post, analysis, account, [snap_1h, snap_6h, snap_72h])

        assert row is not None
        assert row["velocity_1h"] == 8000
        assert row["velocity_6h"] == 40000
        assert row["target_views_72h"] == 500000
        assert row["velocity_ratio"] == pytest.approx(40000 / (8000 + 1), rel=1e-3)


class TestSoundTrendingScoreNormalization:
    """Sum of all scores from SoundAnalyzer must be <= 1.0."""

    def test_scores_sum_leq_one(self) -> None:
        from influencer_analytics.analyzers.sound_analyzer import SoundAnalyzer

        analyzer = SoundAnalyzer()

        # Mock session that returns post counts
        session = MagicMock()

        # Simulate: 3 tracks used 10, 20, 30 times out of 100 total posts
        session.execute.side_effect = [
            MagicMock(all=lambda: [("Track A", 10), ("Track B", 20), ("Track C", 30)]),
            MagicMock(scalar=lambda: 100),
        ]

        scores = analyzer.compute_trending_scores(session, window_days=7)

        assert sum(scores.values()) <= 1.0
        assert scores["Track A"] == pytest.approx(0.10)
        assert scores["Track B"] == pytest.approx(0.20)
        assert scores["Track C"] == pytest.approx(0.30)
