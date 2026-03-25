import uuid
from datetime import datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from influencer_analytics.db.models import PostAnalysis


_UPDATABLE_FIELDS = frozenset({
    "sentiment_score", "sentiment_label", "topics", "caption_length",
    "emoji_count", "question_count", "cta_detected", "dominant_colors",
    "visual_style", "image_embedding", "content_category",
})


class AnalysisRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, post_id: uuid.UUID, analysis_data: dict) -> PostAnalysis:
        stmt = pg_insert(PostAnalysis).values(
            post_id=post_id,
            sentiment_score=analysis_data.get("sentiment_score"),
            sentiment_label=analysis_data.get("sentiment_label"),
            topics=analysis_data.get("topics"),
            caption_length=analysis_data.get("caption_length"),
            emoji_count=analysis_data.get("emoji_count"),
            question_count=analysis_data.get("question_count"),
            cta_detected=analysis_data.get("cta_detected"),
            dominant_colors=analysis_data.get("dominant_colors"),
            visual_style=analysis_data.get("visual_style"),
            image_embedding=analysis_data.get("image_embedding"),
            content_category=analysis_data.get("content_category"),
            analyzed_at=datetime.utcnow(),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["post_id"],
            set_={
                "sentiment_score": stmt.excluded.sentiment_score,
                "sentiment_label": stmt.excluded.sentiment_label,
                "topics": stmt.excluded.topics,
                "caption_length": stmt.excluded.caption_length,
                "emoji_count": stmt.excluded.emoji_count,
                "question_count": stmt.excluded.question_count,
                "cta_detected": stmt.excluded.cta_detected,
                "dominant_colors": stmt.excluded.dominant_colors,
                "visual_style": stmt.excluded.visual_style,
                "image_embedding": stmt.excluded.image_embedding,
                "content_category": stmt.excluded.content_category,
                "analyzed_at": datetime.utcnow(),
            },
        ).returning(PostAnalysis)

        result = self._session.execute(stmt)
        analysis = result.scalar_one()
        self._session.commit()
        return analysis

    def update_fields(self, post_id: uuid.UUID, fields: dict) -> PostAnalysis | None:
        """Update only specified fields on an existing PostAnalysis."""
        stmt = select(PostAnalysis).where(PostAnalysis.post_id == post_id)
        analysis = self._session.execute(stmt).scalar_one_or_none()
        if analysis is None:
            return None

        for key, value in fields.items():
            if key in _UPDATABLE_FIELDS:
                setattr(analysis, key, value)
        analysis.analyzed_at = datetime.utcnow()
        self._session.commit()
        return analysis

    def find_by_post_id(self, post_id: uuid.UUID) -> PostAnalysis | None:
        stmt = select(PostAnalysis).where(PostAnalysis.post_id == post_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_analyses_dataframe(self, platform: str | None = None) -> pd.DataFrame:
        from influencer_analytics.db.models import Account, Post

        stmt = select(PostAnalysis).join(Post).join(Account)
        if platform:
            stmt = stmt.where(Account.platform == platform)

        analyses = self._session.execute(stmt).scalars().all()

        records = [
            {
                "id": str(a.id),
                "post_id": str(a.post_id),
                "sentiment_score": a.sentiment_score,
                "sentiment_label": a.sentiment_label,
                "topics": a.topics,
                "caption_length": a.caption_length,
                "emoji_count": a.emoji_count,
                "question_count": a.question_count,
                "cta_detected": a.cta_detected,
                "dominant_colors": a.dominant_colors,
                "visual_style": a.visual_style,
                "content_category": a.content_category,
            }
            for a in analyses
        ]

        return pd.DataFrame(records)
