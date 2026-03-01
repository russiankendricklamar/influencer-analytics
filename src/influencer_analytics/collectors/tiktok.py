import json
import re
import subprocess
from datetime import datetime, timezone
from typing import Sequence

import structlog

from influencer_analytics.collectors.base import (
    BaseCollector,
    CollectedAccount,
    CollectedPost,
)
from influencer_analytics.config import Settings

logger = structlog.get_logger()


class TikTokCollector(BaseCollector):
    """Collects TikTok data via yt-dlp."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def collect_account_info(self, username: str) -> CollectedAccount:
        follower_count = 0
        following_count = 0
        post_count = 0

        # Fetch channel-level stats via --dump-single-json
        try:
            channel_result = subprocess.run(
                [
                    "yt-dlp",
                    "--dump-single-json",
                    f"https://www.tiktok.com/@{username}",
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if channel_result.returncode == 0 and channel_result.stdout.strip():
                channel_data = json.loads(channel_result.stdout.strip())
                follower_count = channel_data.get("channel_follower_count", 0) or 0
                following_count = channel_data.get("channel_following_count", 0) or 0
                post_count = channel_data.get("playlist_count", 0) or 0
                logger.info(
                    "tiktok_channel_stats_fetched",
                    username=username,
                    follower_count=follower_count,
                )
        except Exception as e:
            logger.warning("tiktok_channel_stats_failed", username=username, error=str(e))

        try:
            result = subprocess.run(
                [
                    "yt-dlp",
                    "--dump-json",
                    "--playlist-items", "1",
                    f"https://www.tiktok.com/@{username}",
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0 and result.stdout.strip():
                data = json.loads(result.stdout.strip().split("\n")[0])
                return CollectedAccount(
                    platform="tiktok",
                    username=username,
                    display_name=data.get("uploader", username),
                    follower_count=follower_count,
                    following_count=following_count,
                    post_count=post_count,
                    bio="",
                    profile_url=f"https://www.tiktok.com/@{username}",
                    avatar_url="",
                    platform_metadata={
                        "source": "yt-dlp",
                        "uploader_id": data.get("uploader_id"),
                        "account_stats_available": follower_count > 0,
                    },
                )
        except Exception as e:
            logger.error("tiktok_account_info_failed", username=username, error=str(e))

        return CollectedAccount(
            platform="tiktok",
            username=username,
            display_name=username,
            follower_count=follower_count,
            following_count=following_count,
            post_count=post_count,
            bio="",
            profile_url=f"https://www.tiktok.com/@{username}",
            avatar_url="",
            platform_metadata={
                "source": "fallback",
                "account_stats_available": follower_count > 0,
            },
        )

    def collect_posts(
        self, username: str, max_posts: int = 100
    ) -> Sequence[CollectedPost]:
        url = f"https://www.tiktok.com/@{username}"
        timeout = 600

        stdout = self._run_ytdlp(username, url, timeout)
        if stdout is None:
            return []

        posts: list[CollectedPost] = []

        for line in stdout.strip().split("\n"):
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                collected = self._extract_post(data)
                posts.append(collected)
            except (json.JSONDecodeError, KeyError) as e:
                logger.error("tiktok_parse_error", username=username, error=str(e))

        logger.info(
            "tiktok_collection_complete",
            username=username,
            posts_collected=len(posts),
        )
        return posts

    @staticmethod
    def _run_ytdlp(username: str, url: str, timeout: int) -> str | None:
        """Run yt-dlp with retry: first plain, then with --impersonate on SSL failure."""
        cmd_base = ["yt-dlp", "--dump-json", "--no-download", url]
        cmd_impersonate = [
            "yt-dlp", "--dump-json", "--no-download",
            "--impersonate", "chrome",
            url,
        ]

        for attempt, cmd in enumerate([cmd_base, cmd_impersonate]):
            try:
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                stdout = result.stdout or ""
                if result.returncode == 0 and stdout.strip():
                    return stdout
                if result.returncode != 0 and not stdout.strip():
                    stderr = (result.stderr or "")[:200]
                    is_ssl = "SSL" in stderr or "ssl" in stderr
                    if is_ssl and attempt == 0:
                        logger.info(
                            "tiktok_ytdlp_ssl_retry",
                            username=username,
                        )
                        continue
                    logger.warning(
                        "tiktok_ytdlp_nonzero_exit",
                        username=username,
                        stderr=stderr,
                    )
                    return None
                return stdout
            except subprocess.TimeoutExpired as e:
                raw = e.stdout
                if isinstance(raw, bytes):
                    return raw.decode(errors="replace")
                return raw or ""
            except Exception as e:
                logger.error("tiktok_ytdlp_failed", username=username, error=str(e))
                return None

        return None

    @staticmethod
    def _extract_post(data: dict) -> CollectedPost:
        desc = data.get("description", "")
        hashtags = tuple(re.findall(r"#(\w+)", desc))
        mentions = tuple(re.findall(r"@(\w+)", desc))

        # 1.1: Prefer unix timestamp for precise posted_at
        ts = data.get("timestamp")
        if ts and isinstance(ts, (int, float)):
            posted_at = datetime.fromtimestamp(ts, tz=timezone.utc)
        else:
            upload_date = data.get("upload_date", "")
            if upload_date:
                posted_at = datetime.strptime(upload_date, "%Y%m%d").replace(
                    hour=12, tzinfo=timezone.utc
                )
            else:
                posted_at = datetime.now(tz=timezone.utc)

        # 1.3: Extract save_count from bookmark_count or collect_count
        save_count = data.get("bookmark_count") or data.get("collect_count")
        if save_count is not None:
            save_count = int(save_count)

        # 1.4: Extended platform_metadata
        height = data.get("height", 1) or 1
        width = data.get("width", 0) or 0

        return CollectedPost(
            platform_post_id=str(data.get("id", "")),
            post_type="video",
            caption=desc,
            hashtags=hashtags,
            mentions=mentions,
            like_count=data.get("like_count", 0) or 0,
            comment_count=data.get("comment_count", 0) or 0,
            share_count=data.get("repost_count", 0) or 0,
            view_count=data.get("view_count", 0) or 0,
            save_count=save_count,
            posted_at=posted_at,
            media_urls=(data.get("url", ""),),
            duration_seconds=data.get("duration"),
            platform_metadata={
                "source": "yt-dlp",
                "track": data.get("track"),
                "artist": data.get("artist"),
                "uploader_id": data.get("uploader_id"),
                "music_id": data.get("music_id") or data.get("track_id"),
                "music_title": data.get("track"),
                "music_author": data.get("artist"),
                "is_duet": data.get("is_duet", False),
                "video_ratio": width / height,
            },
        )
