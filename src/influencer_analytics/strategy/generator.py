from dataclasses import dataclass, field

import pandas as pd
import structlog

from influencer_analytics.analyzers.nlp.hashtag_analyzer import HashtagAnalyzer
from influencer_analytics.analyzers.temporal.posting_patterns import PostingPatternAnalyzer
from influencer_analytics.db.repositories.analysis_repo import AnalysisRepository
from influencer_analytics.db.repositories.post_repo import PostRepository

logger = structlog.get_logger()


@dataclass(frozen=True)
class ContentRecommendation:
    category: str
    title: str
    description: str
    confidence: float
    evidence: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ContentStrategy:
    target_platform: str
    recommendations: tuple[ContentRecommendation, ...]
    optimal_posting_times: dict
    recommended_hashtags: tuple[str, ...]
    content_mix: dict
    caption_guidelines: dict
    visual_guidelines: dict
    benchmark_metrics: dict


class StrategyGenerator:
    def __init__(
        self,
        post_repo: PostRepository,
        analysis_repo: AnalysisRepository,
    ) -> None:
        self._post_repo = post_repo
        self._analysis_repo = analysis_repo

    def generate(self, platform: str = "instagram") -> ContentStrategy:
        posts_df = self._post_repo.get_posts_dataframe(platform=platform)
        analyses_df = self._analysis_repo.get_analyses_dataframe(platform=platform)

        if posts_df.empty:
            return self._empty_strategy(platform)

        merged = posts_df.merge(
            analyses_df, left_on="id", right_on="post_id", how="left",
            suffixes=("", "_analysis"),
        )

        # Ensure numeric columns are properly typed
        for col in ("engagement_rate", "like_count", "comment_count", "view_count"):
            if col in merged.columns:
                merged[col] = pd.to_numeric(merged[col], errors="coerce")

        recommendations: list[ContentRecommendation] = []
        recommendations.extend(self._analyze_posting_times(merged))
        recommendations.extend(self._analyze_content_types(merged))
        recommendations.extend(self._analyze_captions(merged))
        recommendations.extend(self._analyze_hashtags(merged))

        pattern_analyzer = PostingPatternAnalyzer()
        patterns = pattern_analyzer.analyze(merged)

        hashtag_analyzer = HashtagAnalyzer()
        hashtag_freq = hashtag_analyzer.analyze_frequency(merged)

        return ContentStrategy(
            target_platform=platform,
            recommendations=tuple(sorted(recommendations, key=lambda r: -r.confidence)),
            optimal_posting_times=patterns.get("optimal_posting_times", {}),
            recommended_hashtags=tuple(
                list(hashtag_freq.get("top_hashtags", {}).keys())[:20]
            ),
            content_mix=self._compute_content_mix(merged),
            caption_guidelines=self._caption_guidelines(merged),
            visual_guidelines=self._visual_guidelines(merged),
            benchmark_metrics=self._compute_benchmarks(merged),
        )

    def _analyze_posting_times(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        recs = []
        if "posted_at" not in df.columns or "engagement_rate" not in df.columns:
            return recs

        df_copy = df.copy()
        df_copy["posted_at"] = pd.to_datetime(df_copy["posted_at"])
        df_copy["hour"] = df_copy["posted_at"].dt.hour
        df_copy["day_of_week"] = df_copy["posted_at"].dt.weekday

        hourly_engagement = df_copy.groupby("hour")["engagement_rate"].mean()
        if not hourly_engagement.empty:
            best_hours = hourly_engagement.nlargest(3).index.tolist()
            recs.append(ContentRecommendation(
                category="posting_time",
                title=f"Post at {', '.join(f'{h}:00' for h in best_hours)}",
                description=f"These hours show the highest average engagement based on {len(df)} analyzed posts.",
                confidence=min(0.9, len(df) / 200),
                evidence=(f"Based on {len(df)} posts across competitors",),
            ))

        weekend = df_copy[df_copy["day_of_week"] >= 5]["engagement_rate"].mean()
        weekday = df_copy[df_copy["day_of_week"] < 5]["engagement_rate"].mean()
        if weekend > 0 and weekday > 0:
            if weekend > weekday * 1.1:
                recs.append(ContentRecommendation(
                    category="posting_time",
                    title="Weekends outperform weekdays",
                    description=f"Weekend engagement is {((weekend/weekday - 1)*100):.0f}% higher than weekdays.",
                    confidence=0.7,
                ))
            elif weekday > weekend * 1.1:
                recs.append(ContentRecommendation(
                    category="posting_time",
                    title="Weekdays outperform weekends",
                    description=f"Weekday engagement is {((weekday/weekend - 1)*100):.0f}% higher than weekends.",
                    confidence=0.7,
                ))

        return recs

    def _analyze_content_types(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        recs = []
        if "post_type" not in df.columns or "engagement_rate" not in df.columns:
            return recs

        type_engagement = df.groupby("post_type")["engagement_rate"].agg(["mean", "count"])
        type_engagement = type_engagement[type_engagement["count"] >= 3]

        if not type_engagement.empty:
            best_type = type_engagement["mean"].idxmax()
            recs.append(ContentRecommendation(
                category="content_type",
                title=f"Focus on {best_type} content",
                description=f"{best_type.title()} posts have the highest average engagement rate among analyzed accounts.",
                confidence=min(0.85, type_engagement.loc[best_type, "count"] / 50),
                evidence=(
                    f"Average engagement: {type_engagement.loc[best_type, 'mean']:.4f}",
                    f"Sample size: {int(type_engagement.loc[best_type, 'count'])} posts",
                ),
            ))

        return recs

    def _analyze_captions(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        recs = []
        if "caption_length" not in df.columns or "engagement_rate" not in df.columns:
            return recs

        df_valid = df.dropna(subset=["caption_length", "engagement_rate"])
        if df_valid.empty:
            return recs

        median_length = df_valid["caption_length"].median()
        short = df_valid[df_valid["caption_length"] < median_length]["engagement_rate"].mean()
        long = df_valid[df_valid["caption_length"] >= median_length]["engagement_rate"].mean()

        if short > long * 1.1:
            recs.append(ContentRecommendation(
                category="caption",
                title="Keep captions short",
                description=f"Shorter captions (under {int(median_length)} chars) get more engagement.",
                confidence=0.6,
            ))
        elif long > short * 1.1:
            recs.append(ContentRecommendation(
                category="caption",
                title="Write detailed captions",
                description=f"Longer captions (over {int(median_length)} chars) get more engagement.",
                confidence=0.6,
            ))

        if "cta_detected" in df.columns:
            cta = df_valid[df_valid["cta_detected"] == True]["engagement_rate"].mean()  # noqa: E712
            no_cta = df_valid[df_valid["cta_detected"] != True]["engagement_rate"].mean()  # noqa: E712
            if cta > 0 and no_cta > 0 and cta > no_cta * 1.05:
                recs.append(ContentRecommendation(
                    category="caption",
                    title="Include call-to-actions",
                    description=f"Posts with CTAs get {((cta/no_cta - 1)*100):.0f}% more engagement.",
                    confidence=0.65,
                ))

        return recs

    def _analyze_hashtags(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        recs = []
        if "hashtags" not in df.columns or "engagement_rate" not in df.columns:
            return recs

        df_valid = df.dropna(subset=["hashtags", "engagement_rate"])
        df_valid = df_valid.copy()
        df_valid["hashtag_count"] = df_valid["hashtags"].apply(
            lambda x: len(x) if isinstance(x, (list, tuple)) else 0
        )

        if df_valid.empty:
            return recs

        avg_tags = df_valid["hashtag_count"].mean()
        recs.append(ContentRecommendation(
            category="hashtag",
            title=f"Use {int(avg_tags)} hashtags per post",
            description=f"Top AI influencers use an average of {avg_tags:.0f} hashtags per post.",
            confidence=0.7,
        ))

        return recs

    @staticmethod
    def _compute_content_mix(df: pd.DataFrame) -> dict:
        if "post_type" not in df.columns:
            return {}
        counts = df["post_type"].value_counts(normalize=True)
        return {k: round(v * 100, 1) for k, v in counts.items()}

    @staticmethod
    def _caption_guidelines(df: pd.DataFrame) -> dict:
        if "caption_length" not in df.columns:
            return {}
        return {
            "avg_length": int(df["caption_length"].mean()) if not df["caption_length"].isna().all() else 0,
            "median_length": int(df["caption_length"].median()) if not df["caption_length"].isna().all() else 0,
        }

    @staticmethod
    def _visual_guidelines(df: pd.DataFrame) -> dict:
        if "visual_style" not in df.columns:
            return {}
        styles = df["visual_style"].value_counts()
        return {"top_styles": styles.head(5).to_dict()}

    @staticmethod
    def _compute_benchmarks(df: pd.DataFrame) -> dict:
        if "engagement_rate" not in df.columns:
            return {}
        er = df["engagement_rate"].dropna()
        if er.empty:
            return {}
        return {
            "avg_engagement_rate": round(er.mean(), 6),
            "median_engagement_rate": round(er.median(), 6),
            "p75_engagement_rate": round(er.quantile(0.75), 6),
            "top_10_pct_engagement": round(er.quantile(0.9), 6),
        }

    @staticmethod
    def _empty_strategy(platform: str) -> ContentStrategy:
        return ContentStrategy(
            target_platform=platform,
            recommendations=(
                ContentRecommendation(
                    category="data",
                    title="Collect more data",
                    description="No posts found. Run the collection pipeline first.",
                    confidence=1.0,
                ),
            ),
            optimal_posting_times={},
            recommended_hashtags=(),
            content_mix={},
            caption_guidelines={},
            visual_guidelines={},
            benchmark_metrics={},
        )
