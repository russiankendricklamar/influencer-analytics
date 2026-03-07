import time
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from influencer_analytics.collectors.instagram import InstagramCollector
from influencer_analytics.config import Settings


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        ig_username="",
        ig_password="",
        collection_delay_seconds=0,
        ig_delay_seconds=0.01,
        ig_max_retries=2,
        ig_cooldown_seconds=0.01,
    )


@pytest.fixture()
def mock_user() -> MagicMock:
    user = MagicMock()
    user.pk = "12345"
    user.username = "lilmiquela"
    user.full_name = "Lil Miquela"
    user.follower_count = 2400000
    user.following_count = 500
    user.media_count = 1200
    user.biography = "19-year-old robot"
    user.profile_pic_url = "https://example.com/pic.jpg"
    user.is_verified = True
    user.is_business = True
    user.external_url = "https://lilmiquela.com"
    return user


@pytest.fixture()
def mock_image_media() -> MagicMock:
    media = MagicMock()
    media.pk = "12345"
    media.code = "ABC123"
    media.caption_text = "Living my best AI life #aimodel #fashion @brand"
    media.media_type = 1
    media.product_type = "feed"
    media.like_count = 50000
    media.comment_count = 1200
    media.view_count = None
    media.video_url = None
    media.video_duration = None
    media.thumbnail_url = "https://example.com/photo.jpg"
    media.resources = []
    media.taken_at = datetime(2024, 6, 15, 14, 30, 0, tzinfo=UTC)
    media.location = None
    media.accessibility_caption = "Photo of a woman"
    return media


@patch("influencer_analytics.collectors.instagram.Client")
def test_collect_account_info(
    mock_client_cls: MagicMock,
    settings: Settings,
    mock_user: MagicMock,
) -> None:
    mock_client = mock_client_cls.return_value
    mock_client.user_info_by_username.return_value = mock_user

    collector = InstagramCollector(settings)
    account = collector.collect_account_info("lilmiquela")

    assert account.platform == "instagram"
    assert account.username == "lilmiquela"
    assert account.display_name == "Lil Miquela"
    assert account.follower_count == 2400000
    assert account.following_count == 500
    assert account.post_count == 1200
    assert account.bio == "19-year-old robot"
    assert account.platform_metadata["is_verified"] is True


@patch("influencer_analytics.collectors.instagram.Client")
def test_collect_posts(
    mock_client_cls: MagicMock,
    settings: Settings,
    mock_image_media: MagicMock,
) -> None:
    mock_client = mock_client_cls.return_value
    mock_client.user_id_from_username.return_value = "12345"
    mock_client.user_medias_gql.return_value = [mock_image_media]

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


@patch("influencer_analytics.collectors.instagram.Client")
def test_collect_video_post(
    mock_client_cls: MagicMock,
    settings: Settings,
) -> None:
    video_media = MagicMock()
    video_media.pk = "67890"
    video_media.code = "VID456"
    video_media.caption_text = "Check out this reel! #reels"
    video_media.media_type = 2
    video_media.product_type = "clips"
    video_media.like_count = 100000
    video_media.comment_count = 3000
    video_media.view_count = 500000
    video_media.video_url = "https://example.com/video.mp4"
    video_media.video_duration = 30.0
    video_media.thumbnail_url = "https://example.com/thumb.jpg"
    video_media.resources = []
    video_media.taken_at = datetime(2024, 6, 20, 10, 0, 0, tzinfo=UTC)
    video_media.location = None
    video_media.accessibility_caption = None

    mock_client = mock_client_cls.return_value
    mock_client.user_id_from_username.return_value = "12345"
    mock_client.user_medias_gql.return_value = [video_media]

    collector = InstagramCollector(settings)
    posts = collector.collect_posts("lilmiquela", max_posts=1)

    assert len(posts) == 1
    post = posts[0]
    assert post.post_type == "reel"
    assert post.view_count == 500000
    assert post.duration_seconds == 30.0
    assert "video.mp4" in post.media_urls[0]
    assert post.platform_metadata["product_type"] == "clips"


@patch("influencer_analytics.collectors.instagram.Client")
def test_collect_carousel_post(
    mock_client_cls: MagicMock,
    settings: Settings,
) -> None:
    resource1 = MagicMock()
    resource1.video_url = None
    resource1.thumbnail_url = "https://example.com/slide1.jpg"

    resource2 = MagicMock()
    resource2.video_url = None
    resource2.thumbnail_url = "https://example.com/slide2.jpg"

    carousel_media = MagicMock()
    carousel_media.pk = "11111"
    carousel_media.code = "CAR789"
    carousel_media.caption_text = "Swipe for more"
    carousel_media.media_type = 8
    carousel_media.product_type = "feed"
    carousel_media.like_count = 30000
    carousel_media.comment_count = 800
    carousel_media.view_count = None
    carousel_media.video_url = None
    carousel_media.video_duration = None
    carousel_media.thumbnail_url = "https://example.com/slide1.jpg"
    carousel_media.resources = [resource1, resource2]
    carousel_media.taken_at = datetime(2024, 7, 1, 12, 0, 0, tzinfo=UTC)
    carousel_media.location = None
    carousel_media.accessibility_caption = None

    mock_client = mock_client_cls.return_value
    mock_client.user_id_from_username.return_value = "12345"
    mock_client.user_medias_gql.return_value = [carousel_media]

    collector = InstagramCollector(settings)
    posts = collector.collect_posts("lilmiquela", max_posts=1)

    assert posts[0].post_type == "carousel"
    assert len(posts[0].media_urls) == 2


@patch("influencer_analytics.collectors.instagram.Client")
def test_proxy_configured(mock_client_cls: MagicMock) -> None:
    proxy_url = "http://user:pass@proxy.example.com:8080"
    proxy_settings = Settings(
        ig_username="", ig_password="", ig_proxy_url=proxy_url,
    )

    InstagramCollector(proxy_settings)

    mock_client_cls.return_value.set_proxy.assert_called_once_with(proxy_url)


@patch("influencer_analytics.collectors.instagram.Client")
def test_no_proxy_by_default(mock_client_cls: MagicMock) -> None:
    no_proxy_settings = Settings(ig_username="", ig_password="")

    InstagramCollector(no_proxy_settings)

    mock_client_cls.return_value.set_proxy.assert_not_called()


@patch("influencer_analytics.collectors.instagram.Client")
def test_rate_limit_sets_flag(mock_client_cls: MagicMock, settings: Settings) -> None:
    from instagrapi.exceptions import PleaseWaitFewMinutes

    mock_client = mock_client_cls.return_value
    mock_client.user_info_by_username.side_effect = PleaseWaitFewMinutes()

    collector = InstagramCollector(settings)

    with pytest.raises(RuntimeError, match="rate limited"):
        collector.collect_account_info("lilmiquela")

    assert collector.is_rate_limited is True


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
        posted_at=datetime.now(tz=UTC),
        media_urls=("url",),
        duration_seconds=None,
    )

    with pytest.raises(AttributeError):
        post.like_count = 200  # type: ignore[misc]


# --- New tests for retry/cooldown/challenge ---


@patch("influencer_analytics.collectors.instagram.Client")
def test_retry_succeeds_on_second_attempt(
    mock_client_cls: MagicMock,
    settings: Settings,
    mock_user: MagicMock,
) -> None:
    from instagrapi.exceptions import PleaseWaitFewMinutes

    mock_client = mock_client_cls.return_value
    mock_client.user_info_by_username.side_effect = [
        PleaseWaitFewMinutes(),
        mock_user,
    ]

    collector = InstagramCollector(settings)
    account = collector.collect_account_info("lilmiquela")

    assert account.username == "lilmiquela"
    assert collector.is_rate_limited is False
    assert mock_client.user_info_by_username.call_count == 2


@patch("influencer_analytics.collectors.instagram.Client")
def test_cooldown_expires(mock_client_cls: MagicMock) -> None:
    from instagrapi.exceptions import PleaseWaitFewMinutes

    fast_settings = Settings(
        ig_username="",
        ig_password="",
        ig_delay_seconds=0.01,
        ig_max_retries=0,
        ig_cooldown_seconds=0.05,
    )

    mock_client = mock_client_cls.return_value
    mock_client.user_info_by_username.side_effect = PleaseWaitFewMinutes()

    collector = InstagramCollector(fast_settings)

    with pytest.raises(RuntimeError):
        collector.collect_account_info("test")

    assert collector.is_rate_limited is True

    time.sleep(0.06)

    assert collector.is_rate_limited is False


@patch("influencer_analytics.collectors.instagram.Client")
def test_collect_posts_retries(
    mock_client_cls: MagicMock,
    settings: Settings,
    mock_image_media: MagicMock,
) -> None:
    from instagrapi.exceptions import ClientThrottledError

    mock_client = mock_client_cls.return_value
    mock_client.user_id_from_username.side_effect = [
        ClientThrottledError(),
        "12345",
    ]
    mock_client.user_medias_gql.return_value = [mock_image_media]

    collector = InstagramCollector(settings)
    posts = collector.collect_posts("lilmiquela", max_posts=10)

    assert len(posts) == 1
    assert mock_client.user_id_from_username.call_count == 2


@patch("influencer_analytics.collectors.instagram._SESSION_FILE")
@patch("influencer_analytics.collectors.instagram.Client")
def test_session_validation_no_timeline_feed(
    mock_client_cls: MagicMock,
    mock_session_file: MagicMock,
) -> None:
    mock_session_file.exists.return_value = True
    mock_client = mock_client_cls.return_value
    mock_client.user_id = 12345

    settings = Settings(
        ig_username="user",
        ig_password="pass",
        ig_delay_seconds=0.01,
    )
    InstagramCollector(settings)

    mock_client.get_timeline_feed.assert_not_called()


@patch("influencer_analytics.collectors.instagram.Client")
def test_challenge_handler_assigned(
    mock_client_cls: MagicMock,
    settings: Settings,
) -> None:
    mock_client = mock_client_cls.return_value

    InstagramCollector(settings)

    assert mock_client.challenge_code_handler is not None
