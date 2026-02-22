import plotly.express as px
import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.models import Account
from influencer_analytics.db.repositories.post_repo import PostRepository


def render() -> None:
    st.title("Engagement Analysis")

    session = get_session()
    try:
        post_repo = PostRepository(session)
        platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"], key="eng_platform")

        df = post_repo.get_posts_dataframe(platform=platform)

        if df.empty:
            st.info("No data yet. Run `ia collect` first.")
            return

        st.subheader("Engagement Rate Over Time")
        fig_timeline = px.scatter(
            df,
            x="posted_at",
            y="engagement_rate",
            color="post_type",
            title="Engagement Rate by Post",
            hover_data=["like_count", "comment_count"],
        )
        st.plotly_chart(fig_timeline, use_container_width=True)

        st.subheader("Engagement by Content Type")
        fig_box = px.box(
            df,
            x="post_type",
            y="engagement_rate",
            title="Engagement Distribution by Content Type",
        )
        st.plotly_chart(fig_box, use_container_width=True)

        st.subheader("Top Performing Posts")
        top_posts = df.nlargest(10, "engagement_rate")[
            ["posted_at", "post_type", "like_count", "comment_count", "engagement_rate"]
        ]
        st.dataframe(top_posts, use_container_width=True)
    finally:
        session.close()
