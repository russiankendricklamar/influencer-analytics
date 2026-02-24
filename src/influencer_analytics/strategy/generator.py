from dataclasses import dataclass, field

import pandas as pd
import structlog

from influencer_analytics.analyzers.nlp.hashtag_analyzer import HashtagAnalyzer
from influencer_analytics.analyzers.temporal.posting_patterns import PostingPatternAnalyzer
from influencer_analytics.db.repositories.analysis_repo import AnalysisRepository
from influencer_analytics.db.repositories.post_repo import PostRepository

logger = structlog.get_logger()

DAY_NAMES_RU = {
    "Monday": "Понедельник",
    "Tuesday": "Вторник",
    "Wednesday": "Среда",
    "Thursday": "Четверг",
    "Friday": "Пятница",
    "Saturday": "Суббота",
    "Sunday": "Воскресенье",
}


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

        for col in ("engagement_rate", "like_count", "comment_count", "view_count"):
            if col in merged.columns:
                merged[col] = pd.to_numeric(merged[col], errors="coerce")

        recommendations: list[ContentRecommendation] = []
        recommendations.extend(self._analyze_posting_times(merged))
        recommendations.extend(self._analyze_content_types(merged))
        recommendations.extend(self._analyze_captions(merged))
        recommendations.extend(self._analyze_hashtags(merged))
        recommendations.extend(self._analyze_engagement_trends(merged))
        recommendations.extend(self._analyze_video_duration(merged))
        recommendations.extend(self._analyze_posting_frequency(merged))
        recommendations.extend(self._analyze_best_performing(merged))

        pattern_analyzer = PostingPatternAnalyzer()
        patterns = pattern_analyzer.analyze(merged)

        hashtag_analyzer = HashtagAnalyzer()
        hashtag_freq = hashtag_analyzer.analyze_frequency(merged)

        # Переводим дни недели в оптимальных временах
        optimal_times_raw = patterns.get("optimal_posting_times", {})
        optimal_times_ru = {}
        for day_en, hours in optimal_times_raw.items():
            day_ru = DAY_NAMES_RU.get(day_en, day_en)
            optimal_times_ru[day_ru] = hours

        return ContentStrategy(
            target_platform=platform,
            recommendations=tuple(sorted(recommendations, key=lambda r: -r.confidence)),
            optimal_posting_times=optimal_times_ru,
            recommended_hashtags=tuple(
                list(hashtag_freq.get("top_hashtags", {}).keys())[:20]
            ),
            content_mix=self._compute_content_mix(merged),
            caption_guidelines=self._caption_guidelines(merged),
            visual_guidelines=self._visual_guidelines(merged),
            benchmark_metrics=self._compute_benchmarks(merged),
        )

    def generate_personal(
        self,
        platform: str,
        own_username: str,
    ) -> list[ContentRecommendation]:
        """Персональные рекомендации на основе сравнения с конкурентами."""
        posts_df = self._post_repo.get_posts_dataframe(platform=platform)
        if posts_df.empty:
            return []

        for col in ("engagement_rate", "like_count", "comment_count", "view_count"):
            if col in posts_df.columns:
                posts_df[col] = pd.to_numeric(posts_df[col], errors="coerce")

        own_df = posts_df[posts_df["username"] == own_username]
        comp_df = posts_df[posts_df["username"] != own_username]

        if own_df.empty:
            return [ContentRecommendation(
                category="personal",
                title="Нет данных по вашему аккаунту",
                description=f"Аккаунт @{own_username} не найден. Проверьте имя пользователя.",
                confidence=1.0,
            )]

        recs: list[ContentRecommendation] = []

        # ER сравнение
        own_er = own_df["engagement_rate"].mean()
        comp_er = comp_df["engagement_rate"].mean()
        if comp_er > 0 and own_er > 0:
            diff_pct = (own_er / comp_er - 1) * 100
            if diff_pct < -10:
                recs.append(ContentRecommendation(
                    category="personal",
                    title="Engagement Rate ниже конкурентов",
                    description=(
                        f"Ваш средний ER ({own_er:.4f}) на {abs(diff_pct):.0f}% ниже "
                        f"среднего конкурентов ({comp_er:.4f}). "
                        "Попробуйте разнообразить контент и экспериментировать с форматами."
                    ),
                    confidence=0.85,
                    evidence=(
                        f"Ваш ER: {own_er:.4f}",
                        f"Средний ER конкурентов: {comp_er:.4f}",
                    ),
                ))
            elif diff_pct > 10:
                recs.append(ContentRecommendation(
                    category="personal",
                    title="Engagement Rate выше конкурентов!",
                    description=(
                        f"Ваш средний ER ({own_er:.4f}) на {diff_pct:.0f}% выше "
                        f"среднего конкурентов ({comp_er:.4f}). Продолжайте в том же духе!"
                    ),
                    confidence=0.85,
                    evidence=(
                        f"Ваш ER: {own_er:.4f}",
                        f"Средний ER конкурентов: {comp_er:.4f}",
                    ),
                ))

        # Частота постинга
        own_df_copy = own_df.copy()
        own_df_copy["posted_at"] = pd.to_datetime(own_df_copy["posted_at"])
        own_range = (own_df_copy["posted_at"].max() - own_df_copy["posted_at"].min()).days or 1
        own_freq = len(own_df) / (own_range / 7) if own_range > 0 else 0

        comp_freqs = []
        for uname in comp_df["username"].unique():
            u_df = comp_df[comp_df["username"] == uname].copy()
            u_df["posted_at"] = pd.to_datetime(u_df["posted_at"])
            u_range = (u_df["posted_at"].max() - u_df["posted_at"].min()).days or 1
            comp_freqs.append(len(u_df) / (u_range / 7))

        if comp_freqs:
            avg_comp_freq = sum(comp_freqs) / len(comp_freqs)
            if own_freq < avg_comp_freq * 0.7:
                recs.append(ContentRecommendation(
                    category="personal",
                    title="Публикуйте чаще",
                    description=(
                        f"Вы публикуете ~{own_freq:.1f} раз в неделю, "
                        f"конкуренты — ~{avg_comp_freq:.1f} раз. "
                        "Увеличьте частоту для лучших результатов."
                    ),
                    confidence=0.75,
                ))
            elif own_freq > avg_comp_freq * 1.5:
                recs.append(ContentRecommendation(
                    category="personal",
                    title="Высокая частота постинга",
                    description=(
                        f"Вы публикуете ~{own_freq:.1f} раз в неделю, "
                        f"конкуренты — ~{avg_comp_freq:.1f}. "
                        "Убедитесь, что качество не страдает от количества."
                    ),
                    confidence=0.65,
                ))

        # Лайки
        own_likes = own_df["like_count"].mean()
        comp_likes = comp_df["like_count"].mean()
        if comp_likes > 0 and own_likes > 0:
            diff = (own_likes / comp_likes - 1) * 100
            if diff < -20:
                recs.append(ContentRecommendation(
                    category="personal",
                    title="Среднее кол-во лайков ниже",
                    description=(
                        f"Ваш средний показатель лайков ({own_likes:,.0f}) "
                        f"на {abs(diff):.0f}% ниже конкурентов ({comp_likes:,.0f}). "
                        "Анализируйте посты конкурентов с высокими лайками."
                    ),
                    confidence=0.7,
                ))

        # Просмотры (TikTok)
        if "view_count" in own_df.columns:
            own_views = own_df["view_count"].mean()
            comp_views = comp_df["view_count"].mean()
            if comp_views > 0 and own_views > 0:
                diff = (own_views / comp_views - 1) * 100
                if diff < -30:
                    recs.append(ContentRecommendation(
                        category="personal",
                        title="Просмотры ниже конкурентов",
                        description=(
                            f"Среднее кол-во просмотров ({own_views:,.0f}) "
                            f"на {abs(diff):.0f}% ниже конкурентов ({comp_views:,.0f}). "
                            "Работайте над хуками в первые 3 секунды видео."
                        ),
                        confidence=0.7,
                    ))

        return recs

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
                title=f"Публикуйте в {', '.join(f'{h}:00' for h in best_hours)}",
                description=(
                    f"Эти часы показывают наивысший средний engagement "
                    f"на основе {len(df)} проанализированных постов."
                ),
                confidence=min(0.9, len(df) / 200),
                evidence=(f"На основе {len(df)} постов конкурентов",),
            ))

        weekend = df_copy[df_copy["day_of_week"] >= 5]["engagement_rate"].mean()
        weekday = df_copy[df_copy["day_of_week"] < 5]["engagement_rate"].mean()
        if weekend > 0 and weekday > 0:
            if weekend > weekday * 1.1:
                recs.append(ContentRecommendation(
                    category="posting_time",
                    title="Выходные лучше будней",
                    description=(
                        f"Engagement по выходным на {((weekend/weekday - 1)*100):.0f}% выше, "
                        "чем в будни."
                    ),
                    confidence=0.7,
                ))
            elif weekday > weekend * 1.1:
                recs.append(ContentRecommendation(
                    category="posting_time",
                    title="Будни лучше выходных",
                    description=(
                        f"Engagement в будни на {((weekday/weekend - 1)*100):.0f}% выше, "
                        "чем по выходным."
                    ),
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
                title=f"Фокус на {best_type}",
                description=(
                    f"Контент типа «{best_type}» показывает наивысший средний ER "
                    "среди анализируемых аккаунтов."
                ),
                confidence=min(0.85, type_engagement.loc[best_type, "count"] / 50),
                evidence=(
                    f"Средний ER: {type_engagement.loc[best_type, 'mean']:.4f}",
                    f"Выборка: {int(type_engagement.loc[best_type, 'count'])} постов",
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
                title="Короткие подписи работают лучше",
                description=(
                    f"Подписи до {int(median_length)} символов "
                    "получают больше вовлечённости."
                ),
                confidence=0.6,
            ))
        elif long > short * 1.1:
            recs.append(ContentRecommendation(
                category="caption",
                title="Развёрнутые подписи работают лучше",
                description=(
                    f"Подписи от {int(median_length)} символов "
                    "получают больше вовлечённости."
                ),
                confidence=0.6,
            ))

        if "cta_detected" in df.columns:
            cta = df_valid[df_valid["cta_detected"] == True]["engagement_rate"].mean()  # noqa: E712
            no_cta = df_valid[df_valid["cta_detected"] != True]["engagement_rate"].mean()  # noqa: E712
            if cta > 0 and no_cta > 0 and cta > no_cta * 1.05:
                recs.append(ContentRecommendation(
                    category="caption",
                    title="Добавляйте призыв к действию",
                    description=(
                        f"Посты с CTA получают на {((cta/no_cta - 1)*100):.0f}% больше "
                        "вовлечённости."
                    ),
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
            title=f"Используйте ~{int(avg_tags)} хештегов на пост",
            description=(
                f"Топ AI-инфлюенсеры используют в среднем {avg_tags:.0f} хештегов на пост."
            ),
            confidence=0.7,
        ))

        # Анализ оптимального кол-ва хештегов по ER
        if len(df_valid) >= 10:
            bins = [0, 3, 7, 15, 100]
            labels = ["1-3", "4-7", "8-15", "16+"]
            df_valid["tag_bin"] = pd.cut(df_valid["hashtag_count"], bins=bins, labels=labels)
            bin_er = df_valid.groupby("tag_bin", observed=True)["engagement_rate"].mean()
            if not bin_er.empty:
                best_bin = bin_er.idxmax()
                recs.append(ContentRecommendation(
                    category="hashtag",
                    title=f"Оптимальное кол-во хештегов: {best_bin}",
                    description=(
                        f"Посты с {best_bin} хештегами показывают наивысший ER "
                        f"({bin_er[best_bin]:.4f})."
                    ),
                    confidence=0.65,
                ))

        return recs

    def _analyze_engagement_trends(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        """Анализ трендов ER во времени."""
        recs = []
        if "posted_at" not in df.columns or "engagement_rate" not in df.columns:
            return recs

        df_copy = df.copy()
        df_copy["posted_at"] = pd.to_datetime(df_copy["posted_at"])
        df_copy = df_copy.sort_values("posted_at")

        if len(df_copy) < 20:
            return recs

        midpoint = len(df_copy) // 2
        first_half_er = df_copy.iloc[:midpoint]["engagement_rate"].mean()
        second_half_er = df_copy.iloc[midpoint:]["engagement_rate"].mean()

        if first_half_er > 0:
            change_pct = (second_half_er / first_half_er - 1) * 100
            if change_pct > 10:
                recs.append(ContentRecommendation(
                    category="trend",
                    title="Engagement растёт",
                    description=(
                        f"ER вырос на {change_pct:.0f}% в последних постах. "
                        "Контент-стратегия конкурентов улучшается."
                    ),
                    confidence=0.6,
                ))
            elif change_pct < -10:
                recs.append(ContentRecommendation(
                    category="trend",
                    title="Engagement снижается",
                    description=(
                        f"ER снизился на {abs(change_pct):.0f}% в последних постах. "
                        "Возможно, аудитория устала от текущего формата."
                    ),
                    confidence=0.6,
                ))

        return recs

    def _analyze_video_duration(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        """Анализ оптимальной длины видео."""
        recs = []
        if "duration_seconds" not in df.columns or "engagement_rate" not in df.columns:
            return recs

        df_valid = df.dropna(subset=["duration_seconds", "engagement_rate"])
        df_valid = df_valid[df_valid["duration_seconds"] > 0]

        if len(df_valid) < 10:
            return recs

        bins = [0, 15, 30, 60, 180, 10000]
        labels = ["<15с", "15-30с", "30-60с", "1-3мин", "3+ мин"]
        df_valid = df_valid.copy()
        df_valid["dur_bin"] = pd.cut(df_valid["duration_seconds"], bins=bins, labels=labels)

        dur_er = df_valid.groupby("dur_bin", observed=True)["engagement_rate"].agg(["mean", "count"])
        dur_er = dur_er[dur_er["count"] >= 3]

        if not dur_er.empty:
            best_dur = dur_er["mean"].idxmax()
            recs.append(ContentRecommendation(
                category="duration",
                title=f"Оптимальная длина видео: {best_dur}",
                description=(
                    f"Видео длительностью {best_dur} показывают наивысший ER "
                    f"({dur_er.loc[best_dur, 'mean']:.4f}) "
                    f"на выборке из {int(dur_er.loc[best_dur, 'count'])} видео."
                ),
                confidence=min(0.8, dur_er.loc[best_dur, "count"] / 30),
                evidence=(
                    f"Выборка: {int(dur_er.loc[best_dur, 'count'])} видео",
                ),
            ))

        return recs

    def _analyze_posting_frequency(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        """Анализ оптимальной частоты постинга."""
        recs = []
        if "posted_at" not in df.columns or "username" not in df.columns:
            return recs

        df_copy = df.copy()
        df_copy["posted_at"] = pd.to_datetime(df_copy["posted_at"])

        freq_data = []
        for username in df_copy["username"].unique():
            u_df = df_copy[df_copy["username"] == username]
            days_range = (u_df["posted_at"].max() - u_df["posted_at"].min()).days or 1
            posts_week = len(u_df) / (days_range / 7)
            avg_er = u_df["engagement_rate"].mean()
            freq_data.append({"username": username, "posts_week": posts_week, "avg_er": avg_er})

        if len(freq_data) < 3:
            return recs

        freq_df = pd.DataFrame(freq_data)
        best_account = freq_df.loc[freq_df["avg_er"].idxmax()]
        avg_freq = freq_df["posts_week"].mean()

        recs.append(ContentRecommendation(
            category="frequency",
            title=f"Оптимально: ~{avg_freq:.0f} постов в неделю",
            description=(
                f"Лучший по ER аккаунт (@{best_account['username']}) публикует "
                f"~{best_account['posts_week']:.1f} раз в неделю. "
                f"Средняя частота по нише: {avg_freq:.1f} постов/нед."
            ),
            confidence=0.65,
        ))

        return recs

    def _analyze_best_performing(self, df: pd.DataFrame) -> list[ContentRecommendation]:
        """Анализ лучшего контента."""
        recs = []
        if "engagement_rate" not in df.columns:
            return recs

        top_10_pct = df.nlargest(max(1, len(df) // 10), "engagement_rate")
        if top_10_pct.empty:
            return recs

        # Анализ типов в топе
        if "post_type" in top_10_pct.columns:
            top_types = top_10_pct["post_type"].value_counts()
            if not top_types.empty:
                dominant_type = top_types.index[0]
                share = top_types.iloc[0] / len(top_10_pct) * 100
                if share > 50:
                    recs.append(ContentRecommendation(
                        category="content_type",
                        title=f"Топ-контент: {dominant_type}",
                        description=(
                            f"{share:.0f}% самых успешных постов — это «{dominant_type}». "
                            "Делайте упор на этот формат."
                        ),
                        confidence=0.7,
                    ))

        # Время публикации топ-контента
        if "posted_at" in top_10_pct.columns:
            top_10_pct = top_10_pct.copy()
            top_10_pct["posted_at"] = pd.to_datetime(top_10_pct["posted_at"])
            top_10_pct["hour"] = top_10_pct["posted_at"].dt.hour
            top_hour = top_10_pct["hour"].mode()
            if not top_hour.empty:
                recs.append(ContentRecommendation(
                    category="posting_time",
                    title=f"Топ-контент выходит в {top_hour.iloc[0]}:00",
                    description=(
                        "Самые успешные посты чаще всего публикуются "
                        f"около {top_hour.iloc[0]}:00."
                    ),
                    confidence=0.6,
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
                    title="Соберите данные",
                    description="Постов не найдено. Сначала запустите сбор данных.",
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
