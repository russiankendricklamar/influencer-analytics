import streamlit as st

from influencer_analytics.config import get_settings
from influencer_analytics.dashboard.data import load_analyses, load_posts
from influencer_analytics.i18n import CATEGORY_MAP, RU
from influencer_analytics.strategy.content_calendar import ContentCalendarGenerator
from influencer_analytics.strategy.generator import StrategyGenerator

BENCHMARK_LABELS = {
    "avg_engagement_rate": "Средний ER",
    "median_engagement_rate": "Медианный ER",
    "p75_engagement_rate": "75-й перцентиль ER",
    "top_10_pct_engagement": "Топ-10% ER",
}


def render() -> None:
    platform = st.session_state.platform
    st.title(RU["strategy_title"].format(platform=platform.upper()))

    class _RestPostRepo:
        def get_posts_dataframe(self, platform=None):
            return load_posts(platform)

    class _RestAnalysisRepo:
        def get_analyses_dataframe(self, platform=None):
            return load_analyses(platform)

    if True:
        generator = StrategyGenerator(
            post_repo=_RestPostRepo(),
            analysis_repo=_RestAnalysisRepo(),
        )

        strategy = generator.generate(platform=platform)

        # ── Рекомендации ──
        st.subheader(RU["recommendations"])
        for i, rec in enumerate(strategy.recommendations, 1):
            cat_label = CATEGORY_MAP.get(rec.category, rec.category)
            with st.expander(f"{i}. [{cat_label}] {rec.title} ({rec.confidence:.0%})", expanded=i <= 3):
                st.write(rec.description)
                if rec.evidence:
                    for e in rec.evidence:
                        st.caption(e)

        # ── Персональные рекомендации ──
        settings = get_settings()
        own_username = settings.own_tiktok_username if platform == "tiktok" else ""
        if own_username:
            personal_recs = generator.generate_personal(platform=platform, own_username=own_username)
            if personal_recs:
                st.divider()
                st.subheader(RU["personal_recs"])
                for i, rec in enumerate(personal_recs, 1):
                    with st.expander(f"{i}. {rec.title} ({rec.confidence:.0%})", expanded=True):
                        st.write(rec.description)
                        if rec.evidence:
                            for e in rec.evidence:
                                st.caption(e)

        st.divider()

        col1, col2 = st.columns(2)

        with col1:
            st.subheader(RU["optimal_times"])
            if strategy.optimal_posting_times:
                for day, hours in strategy.optimal_posting_times.items():
                    st.write(f"**{day}**: {', '.join(f'{h}:00' for h in hours)}")
            else:
                st.info(RU["not_enough_data"])

        with col2:
            st.subheader(RU["content_mix"])
            if strategy.content_mix:
                for ctype, pct in strategy.content_mix.items():
                    st.progress(pct / 100, text=f"**{ctype}**: {pct}%")
            else:
                st.info(RU["not_enough_data"])

        st.divider()

        # ── Хештеги ──
        st.subheader(RU["recommended_hashtags"])
        if strategy.recommended_hashtags:
            tags = " ".join(f"`#{tag}`" for tag in strategy.recommended_hashtags[:20])
            st.markdown(tags)
        else:
            st.info(RU["not_enough_data"])

        # ── Бенчмарки ──
        if strategy.benchmark_metrics:
            st.divider()
            st.subheader(RU["benchmarks"])
            cols = st.columns(len(strategy.benchmark_metrics))
            for col, (metric, value) in zip(cols, strategy.benchmark_metrics.items()):
                label = BENCHMARK_LABELS.get(metric, metric.replace("_", " ").title())
                col.metric(label, f"{value:.4f}")

        # ── Календарь ──
        st.divider()
        st.subheader(RU["weekly_calendar"])
        calendar_gen = ContentCalendarGenerator()
        calendar = calendar_gen.generate_weekly_calendar(
            optimal_times=strategy.optimal_posting_times,
            content_mix=strategy.content_mix,
            recommended_hashtags=strategy.recommended_hashtags,
        )

        if calendar:
            for slot in calendar:
                st.write(
                    f"**{slot.day_of_week} {slot.time}** — "
                    f"{slot.content_type}: {slot.suggested_topic}"
                )
                st.caption(f"Хештеги: {' '.join(f'#{t}' for t in slot.hashtag_set)}")
        else:
            st.info(RU["collect_more"])

        # ── Подписи ──
        if strategy.caption_guidelines:
            st.divider()
            st.subheader(RU["caption_guidelines"])
            cg = strategy.caption_guidelines
            if cg.get("avg_length"):
                st.write(RU["avg_caption_len"].format(n=cg["avg_length"]))
            if cg.get("median_length"):
                st.write(RU["median_caption_len"].format(n=cg["median_length"]))



render()
