"""Fetch TikTok profile stats (follower count, etc.) via web scraping."""

import json
import re

import requests
import structlog

logger = structlog.get_logger()

_PROFILE_URL = "https://www.tiktok.com/@{username}"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def get_profile_stats(username: str) -> dict:
    """Return profile stats dict with keys: follower_count, following_count,
    heart_count, video_count.  Returns empty dict on failure."""
    url = _PROFILE_URL.format(username=username)

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("tiktok_profile_fetch_failed", username=username, error=str(exc))
        return {}

    html = resp.text

    # Strategy 1: parse __UNIVERSAL_DATA_FOR_REHYDRATION__ JSON
    stats = _parse_universal_data(html, username)
    if stats:
        return stats

    # Strategy 2: parse SIGI_STATE JSON
    stats = _parse_sigi_state(html, username)
    if stats:
        return stats

    # Strategy 3: regex fallback on meta tags / JSON-LD
    stats = _parse_meta_fallback(html, username)
    if stats:
        return stats

    logger.warning("tiktok_profile_parse_failed", username=username)
    return {}


def _parse_universal_data(html: str, username: str) -> dict:
    pattern = r'<script\s+id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>'
    match = re.search(pattern, html, re.DOTALL)
    if not match:
        return {}

    try:
        data = json.loads(match.group(1))
        # Navigate to user stats — structure varies
        default_scope = data.get("__DEFAULT_SCOPE__", {})
        user_detail = default_scope.get("webapp.user-detail", {})
        user_info = user_detail.get("userInfo", {})
        stats = user_info.get("stats", {})

        if stats:
            return {
                "follower_count": stats.get("followerCount", 0),
                "following_count": stats.get("followingCount", 0),
                "heart_count": stats.get("heartCount", 0),
                "video_count": stats.get("videoCount", 0),
            }
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.debug("universal_data_parse_error", username=username, error=str(exc))

    return {}


def _parse_sigi_state(html: str, username: str) -> dict:
    pattern = r'<script\s+id="SIGI_STATE"[^>]*>(.*?)</script>'
    match = re.search(pattern, html, re.DOTALL)
    if not match:
        return {}

    try:
        data = json.loads(match.group(1))
        user_module = data.get("UserModule", {})
        stats_map = user_module.get("stats", {})

        # Find stats by username
        user_stats = stats_map.get(username, {})
        if user_stats:
            return {
                "follower_count": user_stats.get("followerCount", 0),
                "following_count": user_stats.get("followingCount", 0),
                "heart_count": user_stats.get("heartCount", 0),
                "video_count": user_stats.get("videoCount", 0),
            }
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.debug("sigi_state_parse_error", username=username, error=str(exc))

    return {}


def _parse_meta_fallback(html: str, username: str) -> dict:
    """Try to extract follower count from meta tags or embedded JSON."""
    # Look for followerCount in any JSON blob
    match = re.search(r'"followerCount"\s*:\s*(\d+)', html)
    if match:
        follower_count = int(match.group(1))
        following_match = re.search(r'"followingCount"\s*:\s*(\d+)', html)
        heart_match = re.search(r'"heartCount"\s*:\s*(\d+)', html)
        video_match = re.search(r'"videoCount"\s*:\s*(\d+)', html)

        return {
            "follower_count": follower_count,
            "following_count": int(following_match.group(1)) if following_match else 0,
            "heart_count": int(heart_match.group(1)) if heart_match else 0,
            "video_count": int(video_match.group(1)) if video_match else 0,
        }

    return {}
