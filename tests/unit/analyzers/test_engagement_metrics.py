import pytest

from influencer_analytics.analyzers.engagement.metrics import (
    EngagementMetrics,
    calculate_engagement,
)


def test_basic_engagement() -> None:
    result = calculate_engagement(
        likes=1000,
        comments=100,
        shares=50,
        saves=None,
        views=None,
        followers=10000,
    )

    assert result.engagement_rate == pytest.approx(0.115)
    assert result.like_rate == pytest.approx(0.1)
    assert result.comment_rate == pytest.approx(0.01)
    assert result.share_rate == pytest.approx(0.005)
    assert result.save_rate is None
    assert result.view_through_rate is None


def test_engagement_with_all_metrics() -> None:
    result = calculate_engagement(
        likes=5000,
        comments=500,
        shares=200,
        saves=300,
        views=100000,
        followers=50000,
    )

    assert result.save_rate == pytest.approx(0.006)
    assert result.view_through_rate == pytest.approx(2.0)


def test_zero_followers_raises() -> None:
    with pytest.raises(ValueError, match="positive"):
        calculate_engagement(
            likes=100,
            comments=10,
            shares=None,
            saves=None,
            views=None,
            followers=0,
        )


def test_zero_likes_comments_ratio() -> None:
    result = calculate_engagement(
        likes=0,
        comments=10,
        shares=None,
        saves=None,
        views=None,
        followers=1000,
    )

    assert result.comments_to_likes_ratio == 0.0


def test_frozen_dataclass() -> None:
    result = calculate_engagement(
        likes=100, comments=10, shares=None, saves=None, views=None, followers=1000
    )

    with pytest.raises(AttributeError):
        result.engagement_rate = 0.5  # type: ignore[misc]
