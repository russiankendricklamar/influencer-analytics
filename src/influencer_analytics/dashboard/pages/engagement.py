import pandas as pd
import plotly.express as px
import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.post_repo import PostRepository
from influencer_analytics.i18n import RU


def render() -> None:
    platform = st.session_state.platform
    st.title(RU["engagement_title"].format(platform=platform.upper()))

    session = get_session()
    try:
        post_repo = PostRepository(session)
        df = post_repo.get_posts_dataframe(platform=platform)

        if df.empty:
            st.warning(RU["no_data"].format(platform=platform))
            return

        df["posted_at"] = pd.to_datetime(df["posted_at"])

        # ── Фильтр по аккаунту ──
        accounts = [RU["all_accounts"]] + sorted(df["username"].unique().tolist())
        selected = st.selectbox(RU["account_filter"], accounts, key="eng_account")
        if selected != RU["all_accounts"]:
            df = df[df["username"] == selected]

        # ── Ключевые метрики ──
        avg_er = df["engagement_rate"].mean()
        median_er = df["engagement_rate"].median()
        top_10_er = df["engagement_rate"].quantile(0.9)
        avg_likes = df["like_count"].mean()
        avg_comments = df["comment_count"].mean()

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric(RU["avg_er"], f"{avg_er:.4f}")
        c2.metric(RU["median_er"], f"{median_er:.4f}")
        c3.metric(RU["top_10_er"], f"{top_10_er:.4f}")
        c4.metric(RU["avg_likes"], f"{avg_likes:,.0f}")
        c5.metric(RU["avg_comments"], f"{avg_comments:,.0f}")

        st.divider()

        # ── ER во времени + ER по типу контента ──
        col_left, col_right = st.columns(2)

        with col_left:
            fig_scatter = px.scatter(
                df,
                x="posted_at",
                y="engagement_rate",
                color="username",
                title=RU["er_over_time"],
                hover_data=["like_count", "comment_count", "view_count"],
                opacity=0.7,
            )
            fig_scatter.update_layout(height=400)
            st.plotly_chart(fig_scatter, use_container_width=True)

        with col_right:
            fig_box = px.box(
                df,
                x="post_type",
                y="engagement_rate",
                color="post_type",
                title=RU["er_by_type"],
                points="outliers",
            )
            fig_box.update_layout(height=400, showlegend=False)
            st.plotly_chart(fig_box, use_container_width=True)

        # ── Просмотры vs Лайки / Лайки vs Комменты ──
        st.divider()
        col_a, col_b = st.columns(2)

        with col_a:
            if platform == "tiktok" and df["view_count"].notna().any():
                fig_lv = px.scatter(
                    df,
                    x="view_count",
                    y="like_count",
                    color="username",
                    title=RU["views_vs_likes"],
                    hover_data=["engagement_rate"],
                    opacity=0.6,
                    log_x=True,
                    log_y=True,
                )
                fig_lv.update_layout(height=400)
                st.plotly_chart(fig_lv, use_container_width=True)
            else:
                fig_lc = px.scatter(
                    df,
                    x="like_count",
                    y="comment_count",
                    color="username",
                    title=RU["likes_vs_comments"],
                    opacity=0.6,
                )
                fig_lc.update_layout(height=400)
                st.plotly_chart(fig_lc, use_container_width=True)

        with col_b:
            fig_hist = px.histogram(
                df,
                x="engagement_rate",
                nbins=40,
                color="username",
                title=RU["er_distribution"],
                barmode="overlay",
                opacity=0.7,
            )
            fig_hist.update_layout(height=400)
            st.plotly_chart(fig_hist, use_container_width=True)

        # ── Топ-посты ──
        st.divider()
        st.subheader(RU["top_posts"])

        display_cols = ["username", "posted_at", "post_type", "like_count", "comment_count"]
        if platform == "tiktok":
            display_cols += ["share_count", "view_count"]
        display_cols += ["engagement_rate", "caption"]

        available_cols = [c for c in display_cols if c in df.columns]
        top = df.nlargest(15, "engagement_rate")[available_cols].copy()
        if "caption" in top.columns:
            top["caption"] = top["caption"].str[:100]
        st.dataframe(top, use_container_width=True, hide_index=True)

    finally:
        session.close()


render()
