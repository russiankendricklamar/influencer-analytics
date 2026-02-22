from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Sequence


@dataclass(frozen=True)
class CollectedAccount:
    platform: str
    username: str
    display_name: str
    follower_count: int
    following_count: int
    post_count: int
    bio: str
    profile_url: str
    avatar_url: str
    platform_metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CollectedPost:
    platform_post_id: str
    post_type: str
    caption: str
    hashtags: tuple[str, ...]
    mentions: tuple[str, ...]
    like_count: int
    comment_count: int
    share_count: int | None
    view_count: int | None
    save_count: int | None
    posted_at: datetime
    media_urls: tuple[str, ...]
    duration_seconds: int | None
    platform_metadata: dict = field(default_factory=dict)


class BaseCollector(ABC):
    @abstractmethod
    def collect_account_info(self, username: str) -> CollectedAccount:
        ...

    @abstractmethod
    def collect_posts(
        self, username: str, max_posts: int = 100
    ) -> Sequence[CollectedPost]:
        ...
