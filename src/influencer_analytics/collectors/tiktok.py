import re
import time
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
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def collect_account_info(self, username: str) -> CollectedAccount:
        try:
            from TikTokApi import TikTokApi

            with TikTokApi() as api:
                user = api.user(username)
                user_info = user.info()

                user_data = user_info.get("user", {})
                stats = user_info.get("stats", {})

                return CollectedAccount(
                    platform="tiktok",
                    username=username,
                    display_name=user_data.get("nickname", ""),
                    follower_count=stats.get("followerCount", 0),
                    following_count=stats.get("followingCount", 0),
                    post_count=stats.get("videoCount", 0),
                    bio=user_data.get("signature", ""),
                    profile_url=f"https://www.tiktok.com/@{username}",
                    avatar_url=user_data.get("avatarLarger", ""),
                    platform_metadata={
                        "verified": user_data.get("verified", False),
                        "heart_count": stats.get("heartCount", 0),
                    },
                )
        except ImportError:
            logger.warning("tiktok_api_not_available", msg="TikTokApi not installed, using yt-dlp fallback")
            return self._collect_account_via_ytdlp(username)

    def collect_posts(
        self, username: str, max_posts: int = 100
    ) -> Sequence[CollectedPost]:
        try:
            from TikTokApi import TikTokApi

            with TikTokApi() as api:
                user = api.user(username)
                posts: list[CollectedPost] = []

                for i, video in enumerate(user.videos(count=max_posts)):
                    if i >= max_posts:
                        break

                    try:
                        collected = self._extract_tiktok_post(video.as_dict)
                        posts.append(collected)
                        logger.info(
                            "collected_post",
                            platform="tiktok",
                            username=username,
                            index=i,
                        )
                    except Exception as e:
                        logger.error(
                            "post_extraction_failed",
                            platform="tiktok",
                            username=username,
                            index=i,
                            error=str(e),
                        )

                    time.sleep(self._settings.collection_delay_seconds)

                return posts
        except ImportError:
            logger.warning("tiktok_api_not_available")
            return self._collect_posts_via_ytdlp(username, max_posts)
        except Exception as e:
            logger.error("tiktok_collection_failed", username=username, error=str(e))
            return self._collect_posts_via_ytdlp(username, max_posts)

    @staticmethod
    def _extract_tiktok_post(video_data: dict) -> CollectedPost:
        desc = video_data.get("desc", "")
        hashtags = tuple(re.findall(r"#(\w+)", desc))
        mentions = tuple(re.findall(r"@(\w+)", desc))

        stats = video_data.get("stats", {})
        video_info = video_data.get("video", {})
        music_info = video_data.get("music", {})

        from datetime import datetime, timezone

        create_time = video_data.get("createTime", 0)
        posted_at = datetime.fromtimestamp(int(create_time), tz=timezone.utc)

        return CollectedPost(
            platform_post_id=str(video_data.get("id", "")),
            post_type="video",
            caption=desc,
            hashtags=hashtags,
            mentions=mentions,
            like_count=stats.get("diggCount", 0),
            comment_count=stats.get("commentCount", 0),
            share_count=stats.get("shareCount", 0),
            view_count=stats.get("playCount", 0),
            save_count=stats.get("collectCount"),
            posted_at=posted_at,
            media_urls=(video_info.get("downloadAddr", ""),),
            duration_seconds=video_info.get("duration"),
            platform_metadata={
                "music_title": music_info.get("title"),
                "music_author": music_info.get("authorName"),
                "effect_ids": [
                    e.get("id") for e in video_data.get("effectStickers", [])
                ],
            },
        )

    def _collect_account_via_ytdlp(self, username: str) -> CollectedAccount:
        import subprocess
        import json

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
                uploader = data.get("uploader", username)
                return CollectedAccount(
                    platform="tiktok",
                    username=username,
                    display_name=uploader,
                    follower_count=0,
                    following_count=0,
                    post_count=0,
                    bio="",
                    profile_url=f"https://www.tiktok.com/@{username}",
                    avatar_url="",
                    platform_metadata={"source": "yt-dlp"},
                )
        except Exception as e:
            logger.error("ytdlp_fallback_failed", error=str(e))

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
            platform_metadata={"source": "fallback"},
        )

    def _collect_posts_via_ytdlp(
        self, username: str, max_posts: int = 100
    ) -> list[CollectedPost]:
        import subprocess
        import json
        from datetime import datetime, timezone

        posts: list[CollectedPost] = []

        try:
            result = subprocess.run(
                [
                    "yt-dlp",
                    "--dump-json",
                    "--playlist-items", f"1-{max_posts}",
                    "--no-download",
                    f"https://www.tiktok.com/@{username}",
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )

            if result.returncode == 0:
                for line in result.stdout.strip().split("\n"):
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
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

                        post = CollectedPost(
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
                            },
                        )
                        posts.append(post)
                    except (json.JSONDecodeError, KeyError) as e:
                        logger.error("ytdlp_parse_error", error=str(e))

        except Exception as e:
            logger.error("ytdlp_posts_failed", username=username, error=str(e))

        return posts
