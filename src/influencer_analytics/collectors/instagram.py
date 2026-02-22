import re
import time
from typing import Sequence

import structlog
from instaloader import Instaloader, Profile

from influencer_analytics.collectors.base import (
    BaseCollector,
    CollectedAccount,
    CollectedPost,
)
from influencer_analytics.config import Settings

logger = structlog.get_logger()


class InstagramCollector(BaseCollector):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._rate_limited = False
        self._loader = Instaloader(
            download_pictures=False,
            download_videos=False,
            download_video_thumbnails=False,
            download_geotags=False,
            download_comments=False,
            save_metadata=False,
            compress_json=False,
            max_connection_attempts=3,
            request_timeout=30,
        )
        if settings.ig_username and settings.ig_password:
            try:
                self._loader.login(settings.ig_username, settings.ig_password)
                logger.info("instagram_login_success", username=settings.ig_username)
            except Exception as e:
                logger.warning("instagram_login_failed", error=str(e))

    @property
    def is_rate_limited(self) -> bool:
        return self._rate_limited

    def _is_429_error(self, error: Exception) -> bool:
        error_str = str(error).lower()
        return "429" in error_str or "too many requests" in error_str

    def collect_account_info(self, username: str) -> CollectedAccount:
        if self._rate_limited:
            raise RuntimeError("Instagram rate limited — skipping")

        try:
            profile = Profile.from_username(self._loader.context, username)
        except Exception as e:
            if self._is_429_error(e):
                self._rate_limited = True
                logger.error("instagram_429_rate_limited", username=username)
                raise RuntimeError("Instagram 429 — rate limited, skipping all remaining accounts") from e
            raise

        return CollectedAccount(
            platform="instagram",
            username=profile.username,
            display_name=profile.full_name,
            follower_count=profile.followers,
            following_count=profile.followees,
            post_count=profile.mediacount,
            bio=profile.biography,
            profile_url=f"https://www.instagram.com/{profile.username}/",
            avatar_url=profile.profile_pic_url,
            platform_metadata={
                "is_verified": profile.is_verified,
                "is_business": profile.is_business_account,
                "external_url": profile.external_url,
            },
        )

    def collect_posts(
        self, username: str, max_posts: int = 100
    ) -> Sequence[CollectedPost]:
        if self._rate_limited:
            logger.warning("instagram_skipping_rate_limited", username=username)
            return []

        # Use Instagram-specific max_posts limit
        ig_max = min(max_posts, self._settings.ig_max_posts)
        delay = self._settings.ig_delay_seconds

        try:
            profile = Profile.from_username(self._loader.context, username)
        except Exception as e:
            if self._is_429_error(e):
                self._rate_limited = True
                logger.error("instagram_429_on_profile", username=username)
                return []
            raise

        posts: list[CollectedPost] = []
        consecutive_errors = 0

        for i, post in enumerate(profile.get_posts()):
            if i >= ig_max:
                break

            try:
                collected = self._extract_post(post)
                posts.append(collected)
                consecutive_errors = 0

                logger.info(
                    "collected_post",
                    platform="instagram",
                    username=username,
                    post_id=post.shortcode,
                    index=i,
                    total=len(posts),
                )
            except Exception as e:
                if self._is_429_error(e):
                    self._rate_limited = True
                    logger.error(
                        "instagram_429_during_posts",
                        username=username,
                        collected_so_far=len(posts),
                    )
                    break

                consecutive_errors += 1
                logger.error(
                    "post_extraction_failed",
                    platform="instagram",
                    username=username,
                    shortcode=getattr(post, "shortcode", "unknown"),
                    error=str(e),
                    consecutive_errors=consecutive_errors,
                )

                # Backoff on consecutive errors (likely rate limited)
                if consecutive_errors >= 3:
                    backoff = min(60 * consecutive_errors, 300)
                    logger.warning(
                        "rate_limit_backoff",
                        seconds=backoff,
                        consecutive_errors=consecutive_errors,
                    )
                    time.sleep(backoff)

                # Stop after too many consecutive failures
                if consecutive_errors >= 5:
                    logger.error("too_many_errors_stopping", username=username)
                    break

            time.sleep(delay)

        return posts

    @staticmethod
    def _extract_post(post: object) -> CollectedPost:
        caption = post.caption or ""  # type: ignore[union-attr]
        hashtags = tuple(re.findall(r"#(\w+)", caption))
        mentions = tuple(re.findall(r"@(\w+)", caption))

        post_type = "video" if post.is_video else "image"  # type: ignore[union-attr]
        if post.typename == "GraphSidecar":  # type: ignore[union-attr]
            post_type = "carousel"

        media_urls: list[str] = []
        if post.is_video:  # type: ignore[union-attr]
            media_urls.append(post.video_url)  # type: ignore[union-attr]
        else:
            media_urls.append(post.url)  # type: ignore[union-attr]

        return CollectedPost(
            platform_post_id=str(post.mediaid),  # type: ignore[union-attr]
            post_type=post_type,
            caption=caption,
            hashtags=hashtags,
            mentions=mentions,
            like_count=post.likes,  # type: ignore[union-attr]
            comment_count=post.comments,  # type: ignore[union-attr]
            share_count=None,
            view_count=post.video_view_count if post.is_video else None,  # type: ignore[union-attr]
            save_count=None,
            posted_at=post.date_utc,  # type: ignore[union-attr]
            media_urls=tuple(media_urls),
            duration_seconds=post.video_duration if post.is_video else None,  # type: ignore[union-attr]
            platform_metadata={
                "shortcode": post.shortcode,  # type: ignore[union-attr]
                "location": post.location.name if post.location else None,  # type: ignore[union-attr]
                "accessibility_caption": post.accessibility_caption,  # type: ignore[union-attr]
            },
        )
