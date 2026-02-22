import time
from datetime import datetime, timezone
from typing import Sequence

import structlog
from googleapiclient.discovery import build

from influencer_analytics.collectors.base import (
    BaseCollector,
    CollectedAccount,
    CollectedPost,
)
from influencer_analytics.config import Settings

logger = structlog.get_logger()


class YouTubeCollector(BaseCollector):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        if not settings.youtube_api_key:
            raise ValueError("YouTube API key is required. Set IA_YOUTUBE_API_KEY in .env")
        self._youtube = build("youtube", "v3", developerKey=settings.youtube_api_key)

    def _find_channel_id(self, username: str) -> str:
        response = self._youtube.channels().list(
            part="id", forHandle=username
        ).execute()
        items = response.get("items", [])
        if items:
            return items[0]["id"]

        response = self._youtube.search().list(
            part="snippet", q=username, type="channel", maxResults=1
        ).execute()
        items = response.get("items", [])
        if items:
            return items[0]["snippet"]["channelId"]

        raise ValueError(f"YouTube channel not found: {username}")

    def collect_account_info(self, username: str) -> CollectedAccount:
        channel_id = self._find_channel_id(username)
        response = self._youtube.channels().list(
            part="snippet,statistics", id=channel_id
        ).execute()

        channel = response["items"][0]
        snippet = channel["snippet"]
        stats = channel["statistics"]

        return CollectedAccount(
            platform="youtube",
            username=username,
            display_name=snippet.get("title", ""),
            follower_count=int(stats.get("subscriberCount", 0)),
            following_count=0,
            post_count=int(stats.get("videoCount", 0)),
            bio=snippet.get("description", ""),
            profile_url=f"https://www.youtube.com/@{username}",
            avatar_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
            platform_metadata={
                "channel_id": channel_id,
                "view_count": int(stats.get("viewCount", 0)),
                "country": snippet.get("country"),
            },
        )

    def collect_posts(
        self, username: str, max_posts: int = 50
    ) -> Sequence[CollectedPost]:
        channel_id = self._find_channel_id(username)
        video_ids = self._get_video_ids(channel_id, max_posts)

        if not video_ids:
            return []

        posts: list[CollectedPost] = []
        for batch_start in range(0, len(video_ids), 50):
            batch = video_ids[batch_start : batch_start + 50]
            batch_posts = self._get_video_details(batch)
            posts.extend(batch_posts)
            time.sleep(self._settings.collection_delay_seconds)

        logger.info(
            "youtube_collection_complete",
            username=username,
            posts_collected=len(posts),
        )
        return posts

    def _get_video_ids(self, channel_id: str, max_videos: int) -> list[str]:
        video_ids: list[str] = []
        page_token = None

        while len(video_ids) < max_videos:
            request_params = {
                "part": "id",
                "channelId": channel_id,
                "order": "date",
                "type": "video",
                "maxResults": min(50, max_videos - len(video_ids)),
            }
            if page_token:
                request_params["pageToken"] = page_token

            response = self._youtube.search().list(**request_params).execute()

            for item in response.get("items", []):
                video_ids.append(item["id"]["videoId"])

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        return video_ids

    def _get_video_details(self, video_ids: list[str]) -> list[CollectedPost]:
        response = self._youtube.videos().list(
            part="snippet,statistics,contentDetails",
            id=",".join(video_ids),
        ).execute()

        posts: list[CollectedPost] = []

        for item in response.get("items", []):
            try:
                post = self._extract_video(item)
                posts.append(post)
            except Exception as e:
                logger.error(
                    "video_extraction_failed",
                    video_id=item.get("id"),
                    error=str(e),
                )

        return posts

    @staticmethod
    def _extract_video(item: dict) -> CollectedPost:
        snippet = item["snippet"]
        stats = item.get("statistics", {})
        content = item.get("contentDetails", {})

        description = snippet.get("description", "")
        title = snippet.get("title", "")
        full_text = f"{title}\n{description}"

        import re

        hashtags = tuple(re.findall(r"#(\w+)", full_text))
        mentions = tuple(re.findall(r"@(\w+)", full_text))

        published_at = snippet.get("publishedAt", "")
        posted_at = datetime.fromisoformat(published_at.replace("Z", "+00:00"))

        duration_str = content.get("duration", "PT0S")
        duration_seconds = _parse_iso8601_duration(duration_str)

        thumbnail_url = (
            snippet.get("thumbnails", {}).get("maxres", {}).get("url")
            or snippet.get("thumbnails", {}).get("high", {}).get("url", "")
        )

        return CollectedPost(
            platform_post_id=item["id"],
            post_type="video",
            caption=f"{title}\n{description}",
            hashtags=hashtags,
            mentions=mentions,
            like_count=int(stats.get("likeCount", 0)),
            comment_count=int(stats.get("commentCount", 0)),
            share_count=None,
            view_count=int(stats.get("viewCount", 0)),
            save_count=None,
            posted_at=posted_at,
            media_urls=(thumbnail_url,),
            duration_seconds=duration_seconds,
            platform_metadata={
                "title": title,
                "tags": snippet.get("tags", []),
                "category_id": snippet.get("categoryId"),
                "default_language": snippet.get("defaultLanguage"),
                "definition": content.get("definition"),
            },
        )


def _parse_iso8601_duration(duration: str) -> int:
    import re

    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration)
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds
