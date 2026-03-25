import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from influencer_analytics.collectors.base import CollectedAccount
from influencer_analytics.db.models import Account


class AccountRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(
        self,
        collected: CollectedAccount,
        account_type: str = "competitor",
        niche: str | None = None,
    ) -> Account:
        values = {
            "platform": collected.platform,
            "username": collected.username,
            "display_name": collected.display_name,
            "account_type": account_type,
            "follower_count": collected.follower_count,
            "following_count": collected.following_count,
            "post_count": collected.post_count,
            "bio": collected.bio,
            "profile_url": collected.profile_url,
            "platform_metadata": collected.platform_metadata,
            "last_collected_at": datetime.utcnow(),
        }
        if niche is not None:
            values["niche"] = niche

        stmt = pg_insert(Account).values(**values)

        update_set = {
            "display_name": stmt.excluded.display_name,
            "follower_count": stmt.excluded.follower_count,
            "following_count": stmt.excluded.following_count,
            "post_count": stmt.excluded.post_count,
            "bio": stmt.excluded.bio,
            "profile_url": stmt.excluded.profile_url,
            "platform_metadata": stmt.excluded.platform_metadata,
            "last_collected_at": stmt.excluded.last_collected_at,
            "updated_at": datetime.utcnow(),
        }
        if niche is not None:
            update_set["niche"] = stmt.excluded.niche

        stmt = stmt.on_conflict_do_update(
            constraint="uq_accounts_platform_username",
            set_=update_set,
        ).returning(Account)

        result = self._session.execute(stmt)
        account = result.scalar_one()
        self._session.commit()
        return account

    def find_by_platform_username(self, platform: str, username: str) -> Account | None:
        stmt = select(Account).where(
            Account.platform == platform,
            Account.username == username,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def find_by_id(self, account_id: uuid.UUID) -> Account | None:
        return self._session.get(Account, account_id)

    def find_all(self, platform: str | None = None, account_type: str | None = None) -> list[Account]:
        stmt = select(Account)
        if platform:
            stmt = stmt.where(Account.platform == platform)
        if account_type:
            stmt = stmt.where(Account.account_type == account_type)
        stmt = stmt.order_by(Account.username)
        return list(self._session.execute(stmt).scalars().all())
