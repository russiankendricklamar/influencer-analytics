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
                    follower_count=0,
                    following_count=0,
                    post_count=0,
                    bio="",
                    profile_url=f"https://www.tiktok.com/@{username}",
                    avatar_url="",
                    platform_metadata={
                        "source": "yt-dlp",
                        "uploader_id": data.get("uploader_id"),
                        "account_stats_available": False,
                    },
                )
        except Exception as e:
            logger.error("tiktok_account_info_failed", username=username, error=str(e))

        return CollectedAccount(
            platform="tiktok",
            username=username,
            display_name=username,
            follower_count=0,
            following_count=0,
            post_count=0,
            bio="",
            profile_url=f"https://www.tiktok.com/@{username}",
            avatar_url="",
            platform_metadata={
                "source": "fallback",
                "account_stats_available": False,
            },
        )

    def collect_posts(
        self, username: str, max_posts: int = 100
    ) -> Sequence[CollectedPost]:
        cmd = [
            "yt-dlp",
            "--dump-json",
            "--no-download",
            f"https://www.tiktok.com/@{username}",
        ]
        timeout = 600

        stdout = ""
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            stdout = result.stdout or ""
            if result.returncode != 0 and not stdout.strip():
                logger.warning(
                    "tiktok_ytdlp_nonzero_exit",
                    username=username,
                    stderr=(result.stderr or "")[:200],
                )
                return []
        except subprocess.TimeoutExpired as e:
            stdout = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            logger.warning(
                "tiktok_ytdlp_timeout_partial",
                username=username,
                timeout_seconds=timeout,
            )
        except Exception as e:
            logger.error("tiktok_ytdlp_failed", username=username, error=str(e))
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
    def _extract_post(data: dict) -> CollectedPost:
        desc = data.get("description", "")
        hashtags = tuple(re.findall(r"#(\w+)", desc))
        mentions = tuple(re.findall(r"@(\w+)", desc))

        upload_date = data.get("upload_date", "")
        if upload_date:
            posted_at = datetime.strptime(upload_date, "%Y%m%d").replace(
                tzinfo=timezone.utc
            )
        else:
            posted_at = datetime.now(tz=timezone.utc)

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
            save_count=None,
            posted_at=posted_at,
            media_urls=(data.get("url", ""),),
            duration_seconds=data.get("duration"),
            platform_metadata={
                "source": "yt-dlp",
                "track": data.get("track"),
                "artist": data.get("artist"),
                "uploader_id": data.get("uploader_id"),
            },
        )
