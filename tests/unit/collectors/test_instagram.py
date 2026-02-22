from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from influencer_analytics.collectors.instagram import InstagramCollector
from influencer_analytics.config import Settings


@pytest.fixture()
def settings() -> Settings:
    return Settings(ig_username="", ig_password="", collection_delay_seconds=0)


@pytest.fixture()
def mock_profile() -> MagicMock:
    profile = MagicMock()
    profile.username = "lilmiquela"
    profile.full_name = "Lil Miquela"
    profile.followers = 2400000
    profile.followees = 500
    profile.mediacount = 1200
    profile.biography = "19-year-old robot"
    profile.profile_pic_url = "https://example.com/pic.jpg"
    profile.is_verified = True
    profile.is_business_account = True
    profile.external_url = "https://lilmiquela.com"
    return profile


@pytest.fixture()
def mock_post() -> MagicMock:
    post = MagicMock()
    post.mediaid = 12345
    post.shortcode = "ABC123"
    post.caption = "Living my best AI life #aimodel #fashion @brand"
    post.is_video = False
    post.typename = "GraphImage"
    post.likes = 50000
    post.comments = 1200
    post.url = "https://example.com/photo.jpg"
    post.date_utc = datetime(2024, 6, 15, 14, 30, 0, tzinfo=timezone.utc)
    post.location = None
    post.accessibility_caption = "Photo of a woman"
    post.video_view_count = None
    post.video_duration = None
    post.video_url = None
    return post


@patch("influencer_analytics.collectors.instagram.Profile")
@patch("influencer_analytics.collectors.instagram.Instaloader")
def test_collect_account_info(
    mock_loader_cls: MagicMock,
    mock_profile_cls: MagicMock,
    settings: Settings,
    mock_profile: MagicMock,
) -> None:
    mock_profile_cls.from_username.return_value = mock_profile

    collector = InstagramCollector(settings)
    account = collector.collect_account_info("lilmiquela")

    assert account.platform == "instagram"
    assert account.username == "lilmiquela"
    assert account.display_name == "Lil Miquela"
    assert account.follower_count == 2400000
    assert account.following_count == 500
    assert account.bio == "19-year-old robot"
    assert account.platform_metadata["is_verified"] is True


@patch("influencer_analytics.collectors.instagram.time")
@patch("influencer_analytics.collectors.instagram.Profile")
@patch("influencer_analytics.collectors.instagram.Instaloader")
def test_collect_posts(
    mock_loader_cls: MagicMock,
    mock_profile_cls: MagicMock,
    mock_time: MagicMock,
    settings: Settings,
    mock_profile: MagicMock,
    mock_post: MagicMock,
) -> None:
    mock_profile.get_posts.return_value = iter([mock_post])
    mock_profile_cls.from_username.return_value = mock_profile

    collector = InstagramCollector(settings)
    posts = collector.collect_posts("lilmiquela", max_posts=10)

    assert len(posts) == 1
    post = posts[0]
    assert post.platform_post_id == "12345"
    assert post.post_type == "image"
    assert post.caption == "Living my best AI life #aimodel #fashion @brand"
    assert post.hashtags == ("aimodel", "fashion")
    assert post.mentions == ("brand",)
    assert post.like_count == 50000
    assert post.comment_count == 1200
    assert post.share_count is None
    assert post.view_count is None
    assert len(post.media_urls) == 1


@patch("influencer_analytics.collectors.instagram.time")
@patch("influencer_analytics.collectors.instagram.Profile")
@patch("influencer_analytics.collectors.instagram.Instaloader")
def test_collect_video_post(
    mock_loader_cls: MagicMock,
    mock_profile_cls: MagicMock,
    mock_time: MagicMock,
    settings: Settings,
    mock_profile: MagicMock,
) -> None:
    video_post = MagicMock()
    video_post.mediaid = 67890
    video_post.shortcode = "VID456"
    video_post.caption = "Check out this reel! #reels"
    video_post.is_video = True
    video_post.typename = "GraphVideo"
    video_post.likes = 100000
    video_post.comments = 3000
    video_post.video_url = "https://example.com/video.mp4"
    video_post.video_view_count = 500000
    video_post.video_duration = 30
    video_post.date_utc = datetime(2024, 6, 20, 10, 0, 0, tzinfo=timezone.utc)
    video_post.location = None
    video_post.accessibility_caption = None
    video_post.url = "https://example.com/thumb.jpg"

    mock_profile.get_posts.return_value = iter([video_post])
    mock_profile_cls.from_username.return_value = mock_profile

    collector = InstagramCollector(settings)
    posts = collector.collect_posts("lilmiquela", max_posts=1)

    assert len(posts) == 1
    post = posts[0]
    assert post.post_type == "video"
    assert post.view_count == 500000
    assert post.duration_seconds == 30
    assert "video.mp4" in post.media_urls[0]


@patch("influencer_analytics.collectors.instagram.time")
@patch("influencer_analytics.collectors.instagram.Profile")
@patch("influencer_analytics.collectors.instagram.Instaloader")
def test_collect_carousel_post(
    mock_loader_cls: MagicMock,
    mock_profile_cls: MagicMock,
    mock_time: MagicMock,
    settings: Settings,
    mock_profile: MagicMock,
) -> None:
    carousel_post = MagicMock()
    carousel_post.mediaid = 11111
    carousel_post.shortcode = "CAR789"
    carousel_post.caption = "Swipe for more"
    carousel_post.is_video = False
    carousel_post.typename = "GraphSidecar"
    carousel_post.likes = 30000
    carousel_post.comments = 800
    carousel_post.url = "https://example.com/slide1.jpg"
    carousel_post.date_utc = datetime(2024, 7, 1, 12, 0, 0, tzinfo=timezone.utc)
    carousel_post.location = None
    carousel_post.accessibility_caption = None
    carousel_post.video_view_count = None
    carousel_post.video_duration = None

    mock_profile.get_posts.return_value = iter([carousel_post])
    mock_profile_cls.from_username.return_value = mock_profile

    collector = InstagramCollector(settings)
    posts = collector.collect_posts("lilmiquela", max_posts=1)

    assert posts[0].post_type == "carousel"


def test_frozen_dataclass() -> None:
    from influencer_analytics.collectors.base import CollectedPost

    post = CollectedPost(
        platform_post_id="123",
        post_type="image",
        caption="test",
        hashtags=("tag1",),
        mentions=(),
        like_count=100,
        comment_count=10,
        share_count=None,
        view_count=None,
        save_count=None,
        posted_at=datetime.utcnow(),
        media_urls=("url",),
        duration_seconds=None,
    )

    with pytest.raises(AttributeError):
        post.like_count = 200  # type: ignore[misc]
