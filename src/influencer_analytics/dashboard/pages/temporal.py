import pandas as pd
import plotly.express as px
import streamlit as st

from influencer_analytics.analyzers.temporal.posting_patterns import PostingPatternAnalyzer
from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.post_repo import PostRepository


def render() -> None:
    st.title("Posting Patterns")

    session = get_session()
    try:
        post_repo = PostRepository(session)
        platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"], key="temporal_platform")

        df = post_repo.get_posts_dataframe(platform=platform)

        if df.empty:
            st.info("No data yet. Run `ia collect` first.")
            return

        analyzer = PostingPatternAnalyzer()
        patterns = analyzer.analyze(df)

        st.subheader("Posting Frequency Heatmap")
        freq_data = patterns.get("frequency_heatmap", {}).get("data", [])
        if freq_data:
            freq_df = pd.DataFrame(freq_data)
            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            freq_df["day_name"] = freq_df["day_of_week"].map(lambda x: day_names[x])

            fig_freq = px.density_heatmap(
                freq_df,
                x="hour",
                y="day_name",
                z="count",
                title="When Do AI Influencers Post?",
                labels={"hour": "Hour of Day", "day_name": "Day"},
                category_orders={"day_name": day_names},
            )
            st.plotly_chart(fig_freq, use_container_width=True)

        st.subheader("Posting Frequency Stats")
        freq_stats = patterns.get("posting_frequency", {})
        if freq_stats:
            col1, col2, col3 = st.columns(3)
            col1.metric("Posts/Week", freq_stats.get("avg_posts_per_week", 0))
            col2.metric("Avg Gap (hours)", freq_stats.get("avg_gap_hours", 0))
            col3.metric("Total Posts", freq_stats.get("total_posts", 0))

        optimal = patterns.get("optimal_posting_times", {})
        if optimal:
            st.subheader("Optimal Posting Times")
            for day, hours in optimal.items():
                st.write(f"**{day}**: {', '.join(f'{h}:00' for h in hours)}")
    finally:
        session.close()
