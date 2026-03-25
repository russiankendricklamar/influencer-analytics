import uuid
from datetime import datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from influencer_analytics.collectors.base import CollectedPost
from influencer_analytics.db.models import Post


class PostRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, account_id: uuid.UUID, collected: CollectedPost) -> Post:
        stmt = pg_insert(Post).values(
            account_id=account_id,
            platform_post_id=collected.platform_post_id,
            post_type=collected.post_type,
            caption=collected.caption,
            hashtags=list(collected.hashtags),
            mentions=list(collected.mentions),
            like_count=collected.like_count,
            comment_count=collected.comment_count,
            share_count=collected.share_count,
            view_count=collected.view_count,
            save_count=collected.save_count,
            posted_at=collected.posted_at,
            media_urls=list(collected.media_urls),
            duration_seconds=collected.duration_seconds,
            platform_metadata=collected.platform_metadata,
            collected_at=datetime.utcnow(),
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_posts_account_platform_id",
            set_={
                "like_count": stmt.excluded.like_count,
                "comment_count": stmt.excluded.comment_count,
                "share_count": stmt.excluded.share_count,
                "view_count": stmt.excluded.view_count,
                "save_count": stmt.excluded.save_count,
                "collected_at": stmt.excluded.collected_at,
                "updated_at": datetime.utcnow(),
            },
        ).returning(Post)

        result = self._session.execute(stmt)
        post = result.scalar_one()
        self._session.commit()
        return post

    def upsert_many(
        self, account_id: uuid.UUID, posts: list[CollectedPost]
    ) -> list[Post]:
        return [self.upsert(account_id, post) for post in posts]

    def find_by_account(
        self,
        account_id: uuid.UUID,
        limit: int = 500,
    ) -> list[Post]:
        stmt = (
            select(Post)
            .where(Post.account_id == account_id)
            .order_by(Post.posted_at.desc())
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def find_unanalyzed(self, limit: int = 100) -> list[Post]:
        from influencer_analytics.db.models import PostAnalysis

        stmt = (
            select(Post)
            .outerjoin(PostAnalysis)
            .where(PostAnalysis.id.is_(None))
            .order_by(Post.posted_at.desc())
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def find_with_missing_nlp(self, limit: int = 500) -> list[Post]:
        """Find posts that have a PostAnalysis but with missing NLP fields."""
        from influencer_analytics.db.models import PostAnalysis

        from sqlalchemy import or_

        stmt = (
            select(Post)
            .join(PostAnalysis)
            .where(
                or_(
                    PostAnalysis.sentiment_score.is_(None),
                    PostAnalysis.topics.is_(None),
                    PostAnalysis.content_category.is_(None),
                )
            )
            .order_by(Post.posted_at.desc())
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def find_with_missing_visual(self, limit: int = 500) -> list[Post]:
        """Find posts that have a PostAnalysis but missing any visual field."""
        from influencer_analytics.db.models import PostAnalysis

        from sqlalchemy import or_

        stmt = (
            select(Post)
            .join(PostAnalysis)
            .where(
                or_(
                    PostAnalysis.dominant_colors.is_(None),
                    PostAnalysis.visual_style.is_(None),
                    PostAnalysis.image_embedding.is_(None),
                )
            )
            .order_by(Post.posted_at.desc())
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_posts_dataframe(self, platform: str | None = None) -> pd.DataFrame:
        from influencer_analytics.db.models import Account

        stmt = select(Post, Account.username, Account.platform, Account.follower_count).join(Account)
        if platform:
            stmt = stmt.where(Account.platform == platform)
        stmt = stmt.order_by(Post.posted_at)

        rows = self._session.execute(stmt).all()

        records = [
            {
                "id": str(p.id),
                "account_id": str(p.account_id),
                "username": username,
                "platform": plat,
                "follower_count": fc,
                "platform_post_id": p.platform_post_id,
                "post_type": p.post_type,
                "caption": p.caption,
                "hashtags": p.hashtags,
                "mentions": p.mentions,
                "like_count": p.like_count,
                "comment_count": p.comment_count,
                "share_count": p.share_count,
                "view_count": p.view_count,
                "save_count": p.save_count,
                "engagement_rate": p.engagement_rate,
                "posted_at": p.posted_at,
                "duration_seconds": p.duration_seconds,
            }
            for p, username, plat, fc in rows
        ]

        return pd.DataFrame(records)
