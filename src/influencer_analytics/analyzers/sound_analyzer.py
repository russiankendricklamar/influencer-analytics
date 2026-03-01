"""Compute trending scores for TikTok sounds / music tracks."""

from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from influencer_analytics.db.models import Account, Post, PostAnalysis

logger = structlog.get_logger()


class SoundAnalyzer:
    """Scores music tracks by their relative usage frequency."""

    def compute_trending_scores(
        self, session: Session, window_days: int = 7
    ) -> dict[str, float]:
        """Compute sound trending scores for tracks used in the last *window_days*.

        Returns a dict mapping music_title -> score where
        score = (posts with this track) / (total posts in window).
        """
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=window_days)

        # Count posts per music_title in window
        music_title_col = Post.platform_metadata["music_title"].astext
        stmt = (
            select(
                music_title_col.label("music_title"),
                func.count(Post.id).label("cnt"),
            )
            .join(Account, Post.account_id == Account.id)
            .where(Account.platform == "tiktok")
            .where(Post.posted_at > cutoff)
            .where(music_title_col.isnot(None))
            .where(music_title_col != "")
            .group_by(music_title_col)
        )
        rows = session.execute(stmt).all()

        total_posts_stmt = (
            select(func.count(Post.id))
            .join(Account, Post.account_id == Account.id)
            .where(Account.platform == "tiktok")
            .where(Post.posted_at > cutoff)
        )
        total_posts = session.execute(total_posts_stmt).scalar() or 1

        scores: dict[str, float] = {}
        for title, cnt in rows:
            if title:
                scores[title] = cnt / total_posts

        logger.info(
            "sound_trending_scores_computed",
            n_tracks=len(scores),
            window_days=window_days,
            total_posts=total_posts,
        )
        return scores

    def update_post_analysis(self, session: Session, window_days: int = 7) -> int:
        """Update PostAnalysis.topics with sound_trending_score for all posts."""
        scores = self.compute_trending_scores(session, window_days=window_days)
        if not scores:
            logger.info("sound_trending_no_scores")
            return 0

        # Fetch all PostAnalysis records for TikTok posts
        stmt = (
            select(PostAnalysis, Post.platform_metadata)
            .join(Post, PostAnalysis.post_id == Post.id)
            .join(Account, Post.account_id == Account.id)
            .where(Account.platform == "tiktok")
        )
        results = session.execute(stmt).all()

        updated = 0
        for analysis, platform_metadata in results:
            music_title = (platform_metadata or {}).get("music_title")
            score = scores.get(music_title or "", 0.0)

            topics = dict(analysis.topics or {})
            topics["sound_trending_score"] = score
            analysis.topics = topics
            updated += 1

        session.commit()
        logger.info("sound_trending_updated", updated=updated)
        return updated
