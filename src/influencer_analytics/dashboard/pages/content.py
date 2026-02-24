import pandas as pd
import plotly.express as px
import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.analysis_repo import AnalysisRepository
from influencer_analytics.db.repositories.post_repo import PostRepository
from influencer_analytics.i18n import RU


def render() -> None:
    platform = st.session_state.platform
    st.title(RU["content_title"].format(platform=platform.upper()))

    session = get_session()
    try:
        post_repo = PostRepository(session)
        analysis_repo = AnalysisRepository(session)

        posts_df = post_repo.get_posts_dataframe(platform=platform)
        analyses_df = analysis_repo.get_analyses_dataframe(platform=platform)

        if posts_df.empty:
            st.warning(RU["no_data"].format(platform=platform))
            return

        if not analyses_df.empty:
            merged = posts_df.merge(
                analyses_df,
                left_on="id",
                right_on="post_id",
                how="left",
                suffixes=("", "_analysis"),
            )
        else:
            merged = posts_df
            st.info(RU["no_analysis_data"])

        # ── Тональность ──
        if "sentiment_label" in merged.columns and merged["sentiment_label"].notna().any():
            st.subheader(RU["sentiment_analysis"])
            col_left, col_right = st.columns(2)

            with col_left:
                fig_pie = px.pie(
                    merged.dropna(subset=["sentiment_label"]),
                    names="sentiment_label",
                    title=RU["sentiment_distribution"],
                    color_discrete_map={
                        "positive": "#2ecc71",
                        "neutral": "#95a5a6",
                        "negative": "#e74c3c",
                    },
                )
                fig_pie.update_layout(height=350)
                st.plotly_chart(fig_pie, use_container_width=True)

            with col_right:
                if "sentiment_score" in merged.columns:
                    fig_sent_er = px.scatter(
                        merged.dropna(subset=["sentiment_score", "engagement_rate"]),
                        x="sentiment_score",
                        y="engagement_rate",
                        color="username",
                        title=RU["sentiment_vs_er"],
                        opacity=0.6,
                    )
                    fig_sent_er.update_layout(height=350)
                    st.plotly_chart(fig_sent_er, use_container_width=True)

            st.divider()

        # ── Анализ подписей ──
        if "caption_length" in merged.columns and merged["caption_length"].notna().any():
            st.subheader(RU["caption_analysis"])
            col_a, col_b = st.columns(2)

            with col_a:
                fig_cap = px.scatter(
                    merged.dropna(subset=["caption_length", "engagement_rate"]),
                    x="caption_length",
                    y="engagement_rate",
                    color="username",
                    title=RU["caption_len_vs_er"],
                    opacity=0.6,
                )
                fig_cap.update_layout(height=380)
                st.plotly_chart(fig_cap, use_container_width=True)

            with col_b:
                if "emoji_count" in merged.columns:
                    fig_emoji = px.scatter(
                        merged.dropna(subset=["emoji_count", "engagement_rate"]),
                        x="emoji_count",
                        y="engagement_rate",
                        color="username",
                        title=RU["emoji_vs_er"],
                        opacity=0.6,
                    )
                    fig_emoji.update_layout(height=380)
                    st.plotly_chart(fig_emoji, use_container_width=True)

            st.divider()

        # ── Хештеги ──
        st.subheader(RU["hashtag_analysis"])
        all_hashtags = merged["hashtags"].dropna().explode()
        if not all_hashtags.empty:
            top_tags = all_hashtags.value_counts().head(20)
            col1, col2 = st.columns(2)

            with col1:
                fig_tags = px.bar(
                    x=top_tags.values,
                    y=top_tags.index,
                    orientation="h",
                    title=RU["top_hashtags"],
                    labels={"x": "Кол-во", "y": "Хештег"},
                )
                fig_tags.update_layout(height=500, yaxis={"autorange": "reversed"})
                st.plotly_chart(fig_tags, use_container_width=True)

            with col2:
                merged_ht = merged.copy()
                merged_ht["hashtag_count"] = merged_ht["hashtags"].apply(
                    lambda x: len(x) if isinstance(x, (list, tuple)) else 0
                )
                fig_htc = px.box(
                    merged_ht,
                    x="hashtag_count",
                    y="engagement_rate",
                    title=RU["hashtag_count_vs_er"],
                )
                fig_htc.update_layout(height=500)
                st.plotly_chart(fig_htc, use_container_width=True)
        else:
            st.info(RU["no_hashtag_data"])

    finally:
        session.close()


render()
