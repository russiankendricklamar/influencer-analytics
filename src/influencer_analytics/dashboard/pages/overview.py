import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.post_repo import PostRepository
from influencer_analytics.i18n import RU


def render() -> None:
    platform = st.session_state.platform
    st.title(RU["overview_title"].format(platform=platform.upper()))

    session = get_session()
    try:
        post_repo = PostRepository(session)
        df = post_repo.get_posts_dataframe(platform=platform)

        if df.empty:
            st.warning(RU["no_data"].format(platform=platform))
            return

        # ── Ключевые метрики ──
        total_posts = len(df)
        total_likes = int(df["like_count"].fillna(0).sum())
        total_comments = int(df["comment_count"].fillna(0).sum())
        total_views = int(df["view_count"].fillna(0).sum())
        total_shares = int(df["share_count"].fillna(0).sum())
        avg_er = df["engagement_rate"].mean()
        unique_accounts = df["username"].nunique()

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric(RU["accounts"], unique_accounts)
        c2.metric(RU["posts"], f"{total_posts:,}")
        c3.metric(RU["likes"], f"{total_likes:,}")
        c4.metric(RU["comments"], f"{total_comments:,}")
        if platform == "tiktok":
            c5.metric(RU["shares"], f"{total_shares:,}")
        else:
            c5.metric(RU["views"], f"{total_views:,}")
        c6.metric(RU["avg_er"], f"{avg_er:.4f}" if avg_er else "N/A")

        st.divider()

        # ── Сравнение аккаунтов ──
        st.subheader(RU["account_comparison"])

        agg_dict = {
            "posts": ("id", "count"),
            "avg_likes": ("like_count", "mean"),
            "avg_comments": ("comment_count", "mean"),
            "avg_er": ("engagement_rate", "mean"),
            "total_likes": ("like_count", "sum"),
        }
        if platform == "tiktok":
            agg_dict["avg_views"] = ("view_count", "mean")
            agg_dict["avg_shares"] = ("share_count", "mean")
            agg_dict["total_views"] = ("view_count", "sum")
        else:
            agg_dict["avg_views"] = ("view_count", "mean")
            agg_dict["total_views"] = ("view_count", "sum")

        account_stats = (
            df.groupby("username")
            .agg(**agg_dict)
            .reset_index()
            .sort_values("avg_er", ascending=False)
        )

        col_left, col_right = st.columns(2)

        with col_left:
            fig = px.bar(
                account_stats,
                x="username",
                y="avg_er",
                title=RU["avg_er_chart"],
                color="avg_er",
                color_continuous_scale="Viridis",
            )
            fig.update_layout(height=380, showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        with col_right:
            fig2 = px.bar(
                account_stats,
                x="username",
                y="avg_likes",
                title=RU["avg_likes_chart"],
                color="avg_likes",
                color_continuous_scale="Reds",
            )
            fig2.update_layout(height=380, showlegend=False)
            st.plotly_chart(fig2, use_container_width=True)

        fmt = {
            "avg_likes": "{:.0f}",
            "avg_comments": "{:.0f}",
            "avg_er": "{:.4f}",
            "total_likes": "{:,.0f}",
        }
        if "avg_views" in account_stats.columns:
            fmt["avg_views"] = "{:.0f}"
            fmt["total_views"] = "{:,.0f}"
        if "avg_shares" in account_stats.columns:
            fmt["avg_shares"] = "{:.0f}"

        st.dataframe(
            account_stats.style.format(fmt),
            use_container_width=True,
            hide_index=True,
        )

        # ── Хронология постов ──
        st.divider()
        st.subheader(RU["posts_timeline"])
        df["posted_at"] = df["posted_at"].astype("datetime64[ns]")
        df["month"] = df["posted_at"].dt.to_period("M").astype(str)

        monthly = df.groupby(["month", "username"]).size().reset_index(name="count")
        fig_timeline = px.bar(
            monthly,
            x="month",
            y="count",
            color="username",
            title=RU["posts_per_month"],
            height=400,
        )
        st.plotly_chart(fig_timeline, use_container_width=True)

    finally:
        session.close()


render()
