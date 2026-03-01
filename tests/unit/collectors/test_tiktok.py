import subprocess
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from influencer_analytics.collectors.tiktok import TikTokCollector
from influencer_analytics.config import Settings


@pytest.fixture()
def settings() -> Settings:
    return Settings(ig_username="", ig_password="")


@pytest.fixture()
def ytdlp_video_json() -> dict:
    """Simulates one JSON line from yt-dlp --dump-json."""
    return {
        "id": "7123456789",
        "description": "Dancing with #ai #model @friend",
        "upload_date": "20240615",
        "timestamp": 1718467200,  # 2024-06-15T16:00:00 UTC
        "like_count": 50000,
        "comment_count": 1200,
        "repost_count": 3000,
        "view_count": 500000,
        "bookmark_count": 8500,
        "url": "https://example.com/video.mp4",
        "duration": 15,
        "track": "Cool Song",
        "artist": "Artist",
        "uploader": "testuser",
        "uploader_id": "testuser123",
        "music_id": "music_abc",
        "is_duet": False,
        "width": 1080,
        "height": 1920,
    }


def test_extract_post(ytdlp_video_json: dict) -> None:
    post = TikTokCollector._extract_post(ytdlp_video_json)

    assert post.platform_post_id == "7123456789"
    assert post.post_type == "video"
    assert post.caption == "Dancing with #ai #model @friend"
    assert post.hashtags == ("ai", "model")
    assert post.mentions == ("friend",)
    assert post.like_count == 50000
    assert post.comment_count == 1200
    assert post.share_count == 3000
    assert post.view_count == 500000
    assert post.save_count == 8500
    assert post.duration_seconds == 15
    assert post.media_urls == ("https://example.com/video.mp4",)
    assert post.platform_metadata["source"] == "yt-dlp"
    assert post.platform_metadata["track"] == "Cool Song"
    assert post.platform_metadata["artist"] == "Artist"
    assert post.platform_metadata["uploader_id"] == "testuser123"
    assert post.platform_metadata["music_id"] == "music_abc"
    assert post.platform_metadata["music_title"] == "Cool Song"
    assert post.platform_metadata["music_author"] == "Artist"
    assert post.platform_metadata["is_duet"] is False
    assert post.platform_metadata["video_ratio"] == pytest.approx(1080 / 1920)

    # Verify unix timestamp used (16:00 UTC, not midnight)
    assert post.posted_at == datetime(2024, 6, 15, 16, 0, 0, tzinfo=timezone.utc)


def test_extract_post_timestamp_preferred_over_upload_date() -> None:
    """Unix timestamp should take priority over upload_date."""
    data = {
        "id": "555",
        "timestamp": 1700000000,  # 2023-11-14T22:13:20 UTC
        "upload_date": "20231115",  # next day — should be ignored
    }
    post = TikTokCollector._extract_post(data)
    assert post.posted_at == datetime.fromtimestamp(1700000000, tz=timezone.utc)


def test_extract_post_upload_date_fallback_with_noon() -> None:
    """When no timestamp, upload_date should use 12:00 UTC."""
    data = {"id": "666", "upload_date": "20240701"}
    post = TikTokCollector._extract_post(data)
    assert post.posted_at == datetime(2024, 7, 1, 12, 0, tzinfo=timezone.utc)


def test_extract_post_empty_description() -> None:
    data = {
        "id": "999",
        "description": "",
        "upload_date": "20240101",
        "like_count": 0,
        "comment_count": 0,
        "repost_count": 0,
        "view_count": 0,
        "url": "",
        "duration": None,
        "track": None,
        "artist": None,
        "uploader_id": None,
    }

    post = TikTokCollector._extract_post(data)

    assert post.caption == ""
    assert post.hashtags == ()
    assert post.mentions == ()
    assert post.like_count == 0
    assert post.share_count == 0


def test_extract_post_missing_fields() -> None:
    """yt-dlp may omit some fields — defaults should kick in."""
    data = {"id": "111"}

    post = TikTokCollector._extract_post(data)

    assert post.platform_post_id == "111"
    assert post.like_count == 0
    assert post.comment_count == 0
    assert post.share_count == 0
    assert post.view_count == 0
    assert post.caption == ""
    assert post.posted_at.tzinfo == timezone.utc
    assert post.save_count is None  # no bookmark_count or collect_count


def test_extract_post_save_count_from_collect_count() -> None:
    """collect_count is an alternative key for save_count."""
    data = {"id": "777", "collect_count": 420}
    post = TikTokCollector._extract_post(data)
    assert post.save_count == 420


def test_extract_post_upload_date_parsing() -> None:
    data = {"id": "222", "upload_date": "20241231"}

    post = TikTokCollector._extract_post(data)

    assert post.posted_at == datetime(2024, 12, 31, 12, 0, tzinfo=timezone.utc)


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_account_info_success(
    mock_run: MagicMock, settings: Settings
) -> None:
    import json

    # First call: --dump-single-json for channel stats
    channel_data = json.dumps({"channel_follower_count": 50000})
    # Second call: --dump-json for account info
    video_data = json.dumps({
        "uploader": "Test User",
        "uploader_id": "testuser123",
    }) + "\n"

    mock_run.side_effect = [
        MagicMock(returncode=0, stdout=channel_data),
        MagicMock(returncode=0, stdout=video_data),
    ]

    collector = TikTokCollector(settings)
    account = collector.collect_account_info("testuser")

    assert account.platform == "tiktok"
    assert account.username == "testuser"
    assert account.display_name == "Test User"
    assert account.follower_count == 50000
    assert account.platform_metadata["source"] == "yt-dlp"
    assert account.platform_metadata["uploader_id"] == "testuser123"
    assert account.platform_metadata["account_stats_available"] is True
    assert account.profile_url == "https://www.tiktok.com/@testuser"


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_account_info_fallback(
    mock_run: MagicMock, settings: Settings
) -> None:
    mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="error")

    collector = TikTokCollector(settings)
    account = collector.collect_account_info("testuser")

    assert account.display_name == "testuser"
    assert account.platform_metadata["source"] == "fallback"


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_account_info_exception(
    mock_run: MagicMock, settings: Settings
) -> None:
    mock_run.side_effect = subprocess.TimeoutExpired(cmd="yt-dlp", timeout=60)

    collector = TikTokCollector(settings)
    account = collector.collect_account_info("testuser")

    assert account.platform_metadata["source"] == "fallback"


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_posts_success(
    mock_run: MagicMock, settings: Settings, ytdlp_video_json: dict
) -> None:
    import json

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=json.dumps(ytdlp_video_json) + "\n",
    )

    collector = TikTokCollector(settings)
    posts = collector.collect_posts("testuser", max_posts=10)

    assert len(posts) == 1
    assert posts[0].platform_post_id == "7123456789"
    assert posts[0].share_count == 3000


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_posts_nonzero_exit(
    mock_run: MagicMock, settings: Settings
) -> None:
    mock_run.return_value = MagicMock(
        returncode=1, stdout="", stderr="ERROR: blocked"
    )

    collector = TikTokCollector(settings)
    posts = collector.collect_posts("testuser")

    assert posts == []


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_posts_exception(
    mock_run: MagicMock, settings: Settings
) -> None:
    mock_run.side_effect = subprocess.TimeoutExpired(cmd="yt-dlp", timeout=300)

    collector = TikTokCollector(settings)
    posts = collector.collect_posts("testuser")

    assert posts == []


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_posts_malformed_json(
    mock_run: MagicMock, settings: Settings
) -> None:
    mock_run.return_value = MagicMock(
        returncode=0,
        stdout="not valid json\n",
    )

    collector = TikTokCollector(settings)
    posts = collector.collect_posts("testuser")

    assert posts == []
