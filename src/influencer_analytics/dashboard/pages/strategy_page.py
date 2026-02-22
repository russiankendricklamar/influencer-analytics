import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.analysis_repo import AnalysisRepository
from influencer_analytics.db.repositories.post_repo import PostRepository
from influencer_analytics.strategy.content_calendar import ContentCalendarGenerator
from influencer_analytics.strategy.generator import StrategyGenerator


def render() -> None:
    st.title("Content Strategy")

    session = get_session()
    try:
        platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"], key="strategy_platform")

        generator = StrategyGenerator(
            post_repo=PostRepository(session),
            analysis_repo=AnalysisRepository(session),
        )

        strategy = generator.generate(platform=platform)

        st.subheader("Recommendations")
        for i, rec in enumerate(strategy.recommendations, 1):
            with st.expander(f"{i}. [{rec.category}] {rec.title} ({rec.confidence:.0%})"):
                st.write(rec.description)
                if rec.evidence:
                    for e in rec.evidence:
                        st.caption(e)

        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Optimal Posting Times")
            if strategy.optimal_posting_times:
                for day, hours in strategy.optimal_posting_times.items():
                    st.write(f"**{day}**: {', '.join(f'{h}:00' for h in hours)}")
            else:
                st.info("Not enough data yet")

        with col2:
            st.subheader("Content Mix")
            if strategy.content_mix:
                for ctype, pct in strategy.content_mix.items():
                    st.write(f"**{ctype}**: {pct}%")
            else:
                st.info("Not enough data yet")

        st.subheader("Recommended Hashtags")
        if strategy.recommended_hashtags:
            tags = " ".join(f"#{tag}" for tag in strategy.recommended_hashtags[:20])
            st.code(tags)
        else:
            st.info("Not enough data yet")

        st.subheader("Benchmarks")
        if strategy.benchmark_metrics:
            cols = st.columns(len(strategy.benchmark_metrics))
            for col, (metric, value) in zip(cols, strategy.benchmark_metrics.items()):
                label = metric.replace("_", " ").title()
                col.metric(label, f"{value:.4f}")

        st.subheader("Weekly Content Calendar")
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
                st.caption(f"Hashtags: {' '.join(f'#{t}' for t in slot.hashtag_set)}")
        else:
            st.info("Collect more data to generate a content calendar")
    finally:
        session.close()
