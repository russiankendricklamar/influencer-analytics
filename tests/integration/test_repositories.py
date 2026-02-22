from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from influencer_analytics.collectors.base import CollectedAccount, CollectedPost
from influencer_analytics.db.repositories.account_repo import AccountRepository
from influencer_analytics.db.repositories.post_repo import PostRepository


@pytest.fixture()
def account_repo(db_session: Session) -> AccountRepository:
    return AccountRepository(db_session)


@pytest.fixture()
def post_repo(db_session: Session) -> PostRepository:
    return PostRepository(db_session)


@pytest.fixture()
def sample_account() -> CollectedAccount:
    return CollectedAccount(
        platform="instagram",
        username="test_account",
        display_name="Test Account",
        follower_count=10000,
        following_count=500,
        post_count=200,
        bio="Test bio",
        profile_url="https://instagram.com/test_account",
        avatar_url="https://example.com/avatar.jpg",
        platform_metadata={"is_verified": True},
    )


@pytest.fixture()
def sample_post() -> CollectedPost:
    return CollectedPost(
        platform_post_id="post_001",
        post_type="image",
        caption="Test caption #test @mention",
        hashtags=("test",),
        mentions=("mention",),
        like_count=500,
        comment_count=50,
        share_count=None,
        view_count=None,
        save_count=None,
        posted_at=datetime(2024, 6, 15, 14, 30, tzinfo=timezone.utc),
        media_urls=("https://example.com/image.jpg",),
        duration_seconds=None,
        platform_metadata={"shortcode": "ABC123"},
    )


def test_upsert_account_creates_new(
    account_repo: AccountRepository, sample_account: CollectedAccount
) -> None:
    account = account_repo.upsert(sample_account)

    assert account.id is not None
    assert account.platform == "instagram"
    assert account.username == "test_account"
    assert account.follower_count == 10000
    assert account.account_type == "competitor"


def test_upsert_account_updates_existing(
    account_repo: AccountRepository, sample_account: CollectedAccount
) -> None:
    account1 = account_repo.upsert(sample_account)

    updated = CollectedAccount(
        platform="instagram",
        username="test_account",
        display_name="Updated Name",
        follower_count=15000,
        following_count=600,
        post_count=250,
        bio="Updated bio",
        profile_url="https://instagram.com/test_account",
        avatar_url="https://example.com/avatar2.jpg",
        platform_metadata={"is_verified": True},
    )
    account2 = account_repo.upsert(updated)

    assert account2.id == account1.id
    assert account2.display_name == "Updated Name"
    assert account2.follower_count == 15000


def test_upsert_account_own_type(account_repo: AccountRepository) -> None:
    own_account = CollectedAccount(
        platform="instagram",
        username="my_own_ai_model",
        display_name="My AI Model",
        follower_count=5000,
        following_count=100,
        post_count=50,
        bio="My AI model account",
        profile_url="https://instagram.com/my_own_ai_model",
        avatar_url="https://example.com/avatar.jpg",
        platform_metadata={},
    )
    account = account_repo.upsert(own_account, account_type="own")
    assert account.account_type == "own"


def test_find_by_platform_username(
    account_repo: AccountRepository, sample_account: CollectedAccount
) -> None:
    account_repo.upsert(sample_account)

    found = account_repo.find_by_platform_username("instagram", "test_account")
    assert found is not None
    assert found.username == "test_account"

    not_found = account_repo.find_by_platform_username("tiktok", "test_account")
    assert not_found is None


def test_upsert_post(
    account_repo: AccountRepository,
    post_repo: PostRepository,
    sample_account: CollectedAccount,
    sample_post: CollectedPost,
) -> None:
    account = account_repo.upsert(sample_account)
    post = post_repo.upsert(account.id, sample_post)

    assert post.id is not None
    assert post.account_id == account.id
    assert post.platform_post_id == "post_001"
    assert post.like_count == 500
    assert post.hashtags == ["test"]


def test_upsert_post_updates_engagement(
    account_repo: AccountRepository,
    post_repo: PostRepository,
    sample_account: CollectedAccount,
    sample_post: CollectedPost,
) -> None:
    account = account_repo.upsert(sample_account)
    post1 = post_repo.upsert(account.id, sample_post)

    updated_post = CollectedPost(
        platform_post_id="post_001",
        post_type="image",
        caption="Test caption #test @mention",
        hashtags=("test",),
        mentions=("mention",),
        like_count=1000,
        comment_count=100,
        share_count=None,
        view_count=None,
        save_count=None,
        posted_at=datetime(2024, 6, 15, 14, 30, tzinfo=timezone.utc),
        media_urls=("https://example.com/image.jpg",),
        duration_seconds=None,
        platform_metadata={"shortcode": "ABC123"},
    )
    post2 = post_repo.upsert(account.id, updated_post)

    assert post2.id == post1.id
    assert post2.like_count == 1000
    assert post2.comment_count == 100
