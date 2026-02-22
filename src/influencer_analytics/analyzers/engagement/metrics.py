from dataclasses import dataclass


@dataclass(frozen=True)
class EngagementMetrics:
    engagement_rate: float
    like_rate: float
    comment_rate: float
    share_rate: float | None
    save_rate: float | None
    view_through_rate: float | None
    comments_to_likes_ratio: float


def calculate_engagement(
    likes: int,
    comments: int,
    shares: int | None,
    saves: int | None,
    views: int | None,
    followers: int,
) -> EngagementMetrics:
    if followers <= 0:
        raise ValueError("Follower count must be positive")

    total_engagement = likes + comments + (shares or 0)

    return EngagementMetrics(
        engagement_rate=total_engagement / followers,
        like_rate=likes / followers,
        comment_rate=comments / followers,
        share_rate=shares / followers if shares is not None else None,
        save_rate=saves / followers if saves is not None else None,
        view_through_rate=views / followers if views is not None else None,
        comments_to_likes_ratio=comments / likes if likes > 0 else 0.0,
    )
