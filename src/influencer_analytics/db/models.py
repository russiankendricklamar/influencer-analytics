import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        default=None,
        onupdate=datetime.utcnow,
    )


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("platform", "username", name="uq_accounts_platform_username"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(200))
    account_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="competitor"
    )  # "own" or "competitor"
    niche: Mapped[str | None] = mapped_column(String(50))
    follower_count: Mapped[int | None] = mapped_column(Integer)
    following_count: Mapped[int | None] = mapped_column(Integer)
    post_count: Mapped[int | None] = mapped_column(Integer)
    bio: Mapped[str | None] = mapped_column(Text)
    profile_url: Mapped[str | None] = mapped_column(String(500))
    avatar_local_path: Mapped[str | None] = mapped_column(String(500))
    platform_metadata: Mapped[dict | None] = mapped_column(JSONB, default=dict)
    last_collected_at: Mapped[datetime | None] = mapped_column()

    posts: Mapped[list["Post"]] = relationship(back_populates="account", cascade="all, delete-orphan")


class Post(TimestampMixin, Base):
    __tablename__ = "posts"
    __table_args__ = (
        UniqueConstraint(
            "account_id", "platform_post_id", name="uq_posts_account_platform_id"
        ),
        Index("idx_posts_posted_at", "posted_at"),
        Index("idx_posts_engagement_rate", "engagement_rate"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False
    )
    platform_post_id: Mapped[str] = mapped_column(String(200), nullable=False)
    post_type: Mapped[str | None] = mapped_column(String(30))
    caption: Mapped[str | None] = mapped_column(Text)
    hashtags: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    mentions: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    like_count: Mapped[int | None] = mapped_column(Integer)
    comment_count: Mapped[int | None] = mapped_column(Integer)
    share_count: Mapped[int | None] = mapped_column(Integer)
    view_count: Mapped[int | None] = mapped_column(BigInteger)
    save_count: Mapped[int | None] = mapped_column(Integer)
    engagement_rate: Mapped[float | None] = mapped_column(Float)
    posted_at: Mapped[datetime] = mapped_column(nullable=False)
    media_urls: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    media_local_paths: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    platform_metadata: Mapped[dict | None] = mapped_column(JSONB, default=dict)
    collected_at: Mapped[datetime | None] = mapped_column()

    account: Mapped["Account"] = relationship(back_populates="posts")
    analysis: Mapped["PostAnalysis | None"] = relationship(
        back_populates="post", uselist=False, cascade="all, delete-orphan"
    )
    engagement_snapshots: Mapped[list["EngagementSnapshot"]] = relationship(
        back_populates="post", cascade="all, delete-orphan"
    )


class PostAnalysis(Base):
    __tablename__ = "post_analyses"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id"), unique=True, nullable=False
    )
    sentiment_score: Mapped[float | None] = mapped_column(Float)
    sentiment_label: Mapped[str | None] = mapped_column(String(20))
    topics: Mapped[dict | None] = mapped_column(JSONB)
    caption_length: Mapped[int | None] = mapped_column(Integer)
    emoji_count: Mapped[int | None] = mapped_column(Integer)
    question_count: Mapped[int | None] = mapped_column(Integer)
    cta_detected: Mapped[bool | None] = mapped_column(Boolean)
    dominant_colors: Mapped[dict | None] = mapped_column(JSONB)
    visual_style: Mapped[str | None] = mapped_column(String(50))
    image_embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    content_category: Mapped[str | None] = mapped_column(String(50))
    analyzed_at: Mapped[datetime | None] = mapped_column()

    post: Mapped["Post"] = relationship(back_populates="analysis")


class EngagementSnapshot(Base):
    __tablename__ = "engagement_snapshots"
    __table_args__ = (
        Index("idx_engagement_post_time", "post_id", "snapshot_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id"), nullable=False
    )
    like_count: Mapped[int | None] = mapped_column(Integer)
    comment_count: Mapped[int | None] = mapped_column(Integer)
    share_count: Mapped[int | None] = mapped_column(Integer)
    view_count: Mapped[int | None] = mapped_column(BigInteger)
    snapshot_at: Mapped[datetime] = mapped_column(nullable=False, default=datetime.utcnow)

    post: Mapped["Post"] = relationship(back_populates="engagement_snapshots")


class StrategyReport(Base):
    __tablename__ = "strategy_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    report_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    accounts_analyzed: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    generated_at: Mapped[datetime] = mapped_column(
        nullable=False, default=datetime.utcnow
    )


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    account_username: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="running"
    )
    posts_collected: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        nullable=False, default=datetime.utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column()
