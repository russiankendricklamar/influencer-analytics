import random
import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypeVar

import structlog
from instagrapi import Client
from instagrapi.exceptions import (
    ChallengeRequired,
    ClientThrottledError,
    PleaseWaitFewMinutes,
)
from instagrapi.mixins.challenge import ChallengeChoice
from requests.exceptions import RetryError
from urllib3.exceptions import MaxRetryError

from influencer_analytics.collectors.base import (
    BaseCollector,
    CollectedAccount,
    CollectedPost,
)
from influencer_analytics.config import Settings

logger = structlog.get_logger()

_SESSION_FILE = Path(__file__).resolve().parent.parent.parent.parent / ".ig_session.json"

_T = TypeVar("_T")

_RATE_LIMIT_ERRORS = (ClientThrottledError, PleaseWaitFewMinutes, RetryError, MaxRetryError)


class InstagramCollector(BaseCollector):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._rate_limited_until: float = 0.0

        base = settings.ig_delay_seconds
        self._client = Client(delay_range=[int(base * 0.5), int(base * 1.5)])
        self._client.challenge_code_handler = self._challenge_handler

        if settings.ig_proxy_url:
            self._client.set_proxy(settings.ig_proxy_url)
            logger.info(
                "instagram_proxy_configured",
                proxy=settings.ig_proxy_url.split("@")[-1],
            )

        self._login(settings)

    @staticmethod
    def _challenge_handler(username: str, choice: ChallengeChoice) -> str:
        if choice == ChallengeChoice.SMS:
            logger.info("instagram_challenge_requested", type="SMS", username=username)
            code = input(f"Enter Instagram SMS code for {username}: ")
        elif choice == ChallengeChoice.EMAIL:
            logger.info("instagram_challenge_requested", type="EMAIL", username=username)
            code = input(f"Enter Instagram email code for {username}: ")
        else:
            logger.warning("instagram_challenge_unknown", choice=str(choice))
            return ""
        return code.strip()

    def _login(self, settings: Settings) -> None:
        if not settings.ig_username or not settings.ig_password:
            return

        if _SESSION_FILE.exists():
            try:
                self._client.load_settings(_SESSION_FILE)
                self._client.login(settings.ig_username, settings.ig_password)
                if not self._client.user_id:
                    raise Exception("Session cookie invalid")
                logger.info("instagram_session_restored", username=settings.ig_username)
                return
            except Exception:
                logger.info("instagram_session_expired_relogin")
                _SESSION_FILE.unlink(missing_ok=True)
                base = settings.ig_delay_seconds
                self._client = Client(delay_range=[int(base * 0.5), int(base * 1.5)])
                self._client.challenge_code_handler = self._challenge_handler
                if settings.ig_proxy_url:
                    self._client.set_proxy(settings.ig_proxy_url)

        try:
            totp_code = ""
            if settings.ig_totp_seed:
                import pyotp
                clean_seed = settings.ig_totp_seed.replace(" ", "")
                totp_code = pyotp.TOTP(clean_seed).now()
                logger.info("instagram_2fa_code_generated")

            self._client.login(
                settings.ig_username,
                settings.ig_password,
                verification_code=totp_code if totp_code else "",
            )
            self._client.dump_settings(_SESSION_FILE)
            logger.info("instagram_login_success", username=settings.ig_username)
        except ChallengeRequired as e:
            logger.warning("instagram_challenge_failed", error=str(e))
        except Exception as e:
            logger.warning("instagram_login_failed", error=str(e))

    @property
    def is_rate_limited(self) -> bool:
        if self._rate_limited_until <= 0.0:
            return False
        if time.monotonic() >= self._rate_limited_until:
            logger.info("instagram_cooldown_expired")
            self._rate_limited_until = 0.0
            return False
        return True

    def _enter_cooldown(self) -> None:
        self._rate_limited_until = time.monotonic() + self._settings.ig_cooldown_seconds
        logger.warning(
            "instagram_entering_cooldown",
            cooldown_seconds=self._settings.ig_cooldown_seconds,
        )

    def _is_rate_limit_error(self, error: Exception) -> bool:
        if isinstance(error, _RATE_LIMIT_ERRORS):
            return True
        error_str = str(error).lower()
        if "429" in error_str or "too many" in error_str:
            return True
        return False

    def _call_with_retry(self, fn: Callable[..., _T], *args: object, **kwargs: object) -> _T:
        max_retries = self._settings.ig_max_retries
        base_delay = self._settings.ig_delay_seconds
        backoff_base = self._settings.ig_backoff_base

        for attempt in range(max_retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                if not self._is_rate_limit_error(exc):
                    raise

                if attempt == max_retries:
                    logger.error(
                        "instagram_retries_exhausted",
                        attempts=max_retries + 1,
                        error=str(exc),
                    )
                    self._enter_cooldown()
                    raise

                delay = base_delay * (backoff_base ** attempt)
                jitter = random.uniform(0, delay * 0.3)
                total_delay = delay + jitter

                logger.warning(
                    "instagram_rate_limited_retrying",
                    attempt=attempt + 1,
                    max_retries=max_retries,
                    delay_seconds=round(total_delay, 1),
                    error=str(exc),
                )
                time.sleep(total_delay)

        raise RuntimeError("Retry loop exited unexpectedly")

    def collect_account_info(self, username: str) -> CollectedAccount:
        if self.is_rate_limited:
            raise RuntimeError("Instagram rate limited — skipping")

        try:
            user = self._call_with_retry(
                self._client.user_info_by_username, username,
            )
        except Exception as exc:
            if self._is_rate_limit_error(exc):
                raise RuntimeError(
                    "Instagram rate limited, skipping remaining accounts",
                ) from exc
            raise

        return CollectedAccount(
            platform="instagram",
            username=user.username,
            display_name=user.full_name,
            follower_count=user.follower_count,
            following_count=user.following_count,
            post_count=user.media_count,
            bio=user.biography or "",
            profile_url=f"https://www.instagram.com/{user.username}/",
            avatar_url=str(user.profile_pic_url) if user.profile_pic_url else "",
            platform_metadata={
                "is_verified": user.is_verified,
                "is_business": user.is_business,
                "external_url": str(user.external_url) if user.external_url else None,
            },
        )

    def collect_posts(
        self, username: str, max_posts: int = 100,
    ) -> Sequence[CollectedPost]:
        if self.is_rate_limited:
            logger.warning("instagram_skipping_rate_limited", username=username)
            return []

        try:
            user_id = self._call_with_retry(
                self._client.user_id_from_username, username,
            )
            medias = self._call_with_retry(
                self._client.user_medias_gql, user_id, amount=max_posts,
            )
        except Exception as exc:
            if self._is_rate_limit_error(exc):
                logger.error("instagram_rate_limited_on_posts", username=username)
                return []
            logger.error("instagram_posts_failed", username=username, error=str(exc))
            return []

        posts: list[CollectedPost] = []

        for i, media in enumerate(medias):
            try:
                collected = self._extract_post(media)
                posts.append(collected)

                logger.info(
                    "collected_post",
                    platform="instagram",
                    username=username,
                    post_id=media.code,
                    index=i,
                    total=len(posts),
                )
            except Exception as exc:
                if self._is_rate_limit_error(exc):
                    self._enter_cooldown()
                    logger.error(
                        "instagram_rate_limited_during_posts",
                        username=username,
                        collected_so_far=len(posts),
                    )
                    break

                logger.error(
                    "post_extraction_failed",
                    platform="instagram",
                    username=username,
                    code=getattr(media, "code", "unknown"),
                    error=str(exc),
                )

        logger.info(
            "instagram_collection_complete",
            username=username,
            posts_collected=len(posts),
        )
        return posts

    @staticmethod
    def _extract_post(media: object) -> CollectedPost:
        caption = media.caption_text or ""  # type: ignore[union-attr]
        hashtags = tuple(re.findall(r"#(\w+)", caption))
        mentions = tuple(re.findall(r"@(\w+)", caption))

        # media_type: 1=image, 2=video, 8=carousel
        media_type = media.media_type  # type: ignore[union-attr]
        product_type = getattr(media, "product_type", None)

        if media_type == 8:
            post_type = "carousel"
        elif media_type == 2:
            post_type = "reel" if product_type == "clips" else "video"
        else:
            post_type = "image"

        media_urls: list[str] = []
        if media.video_url:  # type: ignore[union-attr]
            media_urls.append(str(media.video_url))  # type: ignore[union-attr]
        elif media.resources:  # type: ignore[union-attr]
            for r in media.resources:  # type: ignore[union-attr]
                url = r.video_url or r.thumbnail_url
                if url:
                    media_urls.append(str(url))
        elif media.thumbnail_url:  # type: ignore[union-attr]
            media_urls.append(str(media.thumbnail_url))  # type: ignore[union-attr]

        is_video = media_type == 2

        duration = media.video_duration if is_video else None  # type: ignore[union-attr]

        return CollectedPost(
            platform_post_id=str(media.pk),  # type: ignore[union-attr]
            post_type=post_type,
            caption=caption,
            hashtags=hashtags,
            mentions=mentions,
            like_count=media.like_count or 0,  # type: ignore[union-attr]
            comment_count=media.comment_count or 0,  # type: ignore[union-attr]
            share_count=None,
            view_count=(media.view_count or 0) if is_video else None,  # type: ignore[union-attr]
            save_count=None,
            posted_at=media.taken_at,  # type: ignore[union-attr]
            media_urls=tuple(media_urls) if media_urls else ("",),
            duration_seconds=int(duration) if duration else None,
            platform_metadata={
                "shortcode": media.code,  # type: ignore[union-attr]
                "location": media.location.name if media.location else None,  # type: ignore[union-attr]
                "accessibility_caption": media.accessibility_caption,  # type: ignore[union-attr]
                "product_type": product_type,
            },
        )
