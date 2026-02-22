import plotly.express as px
import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.analysis_repo import AnalysisRepository
from influencer_analytics.db.repositories.post_repo import PostRepository


def render() -> None:
    st.title("Content Analysis")

    session = get_session()
    try:
        analysis_repo = AnalysisRepository(session)
        platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"], key="content_platform")

        analyses_df = analysis_repo.get_analyses_dataframe(platform=platform)

        if analyses_df.empty:
            st.info("No analysis data yet. Run `ia analyze` first.")
            return

        st.subheader("Sentiment Distribution")
        if "sentiment_label" in analyses_df.columns:
            fig_sentiment = px.pie(
                analyses_df,
                names="sentiment_label",
                title="Post Sentiment Distribution",
            )
            st.plotly_chart(fig_sentiment, use_container_width=True)

        st.subheader("Content Categories")
        if "content_category" in analyses_df.columns:
            categories = analyses_df["content_category"].value_counts()
            fig_cat = px.bar(
                x=categories.index,
                y=categories.values,
                title="Content Category Distribution",
                labels={"x": "Category", "y": "Count"},
            )
            st.plotly_chart(fig_cat, use_container_width=True)

        st.subheader("Visual Styles")
        if "visual_style" in analyses_df.columns:
            styles = analyses_df["visual_style"].dropna().value_counts()
            if not styles.empty:
                fig_styles = px.bar(
                    x=styles.index,
                    y=styles.values,
                    title="Visual Style Distribution",
                    labels={"x": "Style", "y": "Count"},
                )
                st.plotly_chart(fig_styles, use_container_width=True)
    finally:
        session.close()
