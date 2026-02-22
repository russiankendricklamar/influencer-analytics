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
        "like_count": 50000,
        "comment_count": 1200,
        "repost_count": 3000,
        "view_count": 500000,
        "url": "https://example.com/video.mp4",
        "duration": 15,
        "track": "Cool Song",
        "artist": "Artist",
        "uploader": "testuser",
        "uploader_id": "testuser123",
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
    assert post.save_count is None
    assert post.duration_seconds == 15
    assert post.media_urls == ("https://example.com/video.mp4",)
    assert post.platform_metadata["source"] == "yt-dlp"
    assert post.platform_metadata["track"] == "Cool Song"
    assert post.platform_metadata["artist"] == "Artist"
    assert post.platform_metadata["uploader_id"] == "testuser123"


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


def test_extract_post_upload_date_parsing() -> None:
    data = {"id": "222", "upload_date": "20241231"}

    post = TikTokCollector._extract_post(data)

    assert post.posted_at == datetime(2024, 12, 31, tzinfo=timezone.utc)


@patch("influencer_analytics.collectors.tiktok.subprocess.run")
def test_collect_account_info_success(
    mock_run: MagicMock, settings: Settings
) -> None:
    import json

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=json.dumps({
            "uploader": "Test User",
            "uploader_id": "testuser123",
        }) + "\n",
    )

    collector = TikTokCollector(settings)
    account = collector.collect_account_info("testuser")

    assert account.platform == "tiktok"
    assert account.username == "testuser"
    assert account.display_name == "Test User"
    assert account.platform_metadata["source"] == "yt-dlp"
    assert account.platform_metadata["uploader_id"] == "testuser123"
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

    cmd = mock_run.call_args[0][0]
    assert "--playlist-items" in cmd
    assert "1-10" in cmd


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


import subprocess
