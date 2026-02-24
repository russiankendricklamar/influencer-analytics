import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.post_repo import PostRepository
from influencer_analytics.i18n import RU


def render() -> None:
    platform = st.session_state.platform
    st.title(RU["temporal_title"].format(platform=platform.upper()))

    session = get_session()
    try:
        post_repo = PostRepository(session)
        df = post_repo.get_posts_dataframe(platform=platform)

        if df.empty:
            st.warning(RU["no_data"].format(platform=platform))
            return

        df["posted_at"] = pd.to_datetime(df["posted_at"])
        df["hour"] = df["posted_at"].dt.hour
        df["day_of_week"] = df["posted_at"].dt.weekday
        df["day_name"] = df["posted_at"].dt.day_name()

        day_labels = RU["day_names"]

        # ── Тепловая карта постинга ──
        st.subheader(RU["when_post"])

        heatmap_data = (
            df.groupby(["day_of_week", "hour"])
            .size()
            .reset_index(name="count")
        )
        pivot = heatmap_data.pivot(index="day_of_week", columns="hour", values="count").fillna(0)
        for h in range(24):
            if h not in pivot.columns:
                pivot[h] = 0
        pivot = pivot[sorted(pivot.columns)]

        fig_heat = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=[f"{h}:00" for h in pivot.columns],
            y=[day_labels[i] for i in pivot.index],
            colorscale="YlOrRd",
            hoverongaps=False,
        ))
        fig_heat.update_layout(
            title=RU["posting_heatmap"],
            height=350,
            xaxis_title=RU["hour"],
            yaxis_title=RU["day"],
        )
        st.plotly_chart(fig_heat, use_container_width=True)

        # ── Тепловая карта ER ──
        st.subheader(RU["when_best"])

        er_heatmap = (
            df.groupby(["day_of_week", "hour"])["engagement_rate"]
            .mean()
            .reset_index()
        )
        pivot_er = er_heatmap.pivot(index="day_of_week", columns="hour", values="engagement_rate").fillna(0)
        for h in range(24):
            if h not in pivot_er.columns:
                pivot_er[h] = 0
        pivot_er = pivot_er[sorted(pivot_er.columns)]

        fig_er_heat = go.Figure(data=go.Heatmap(
            z=pivot_er.values,
            x=[f"{h}:00" for h in pivot_er.columns],
            y=[day_labels[i] for i in pivot_er.index],
            colorscale="Viridis",
            hoverongaps=False,
        ))
        fig_er_heat.update_layout(
            title=RU["er_heatmap"],
            height=350,
            xaxis_title=RU["hour"],
            yaxis_title=RU["day"],
        )
        st.plotly_chart(fig_er_heat, use_container_width=True)

        st.divider()

        # ── Статистика ──
        col1, col2, col3 = st.columns(3)

        day_names_full = RU["day_names_full"]

        with col1:
            st.subheader(RU["best_hours"])
            hourly_er = df.groupby("hour")["engagement_rate"].mean().sort_values(ascending=False)
            for h in hourly_er.head(5).index:
                st.write(f"**{h}:00** — ER: {hourly_er[h]:.4f}")

        with col2:
            st.subheader(RU["best_days"])
            daily_er = df.groupby("day_of_week")["engagement_rate"].mean().sort_values(ascending=False)
            for dow in daily_er.head(5).index:
                name = day_names_full[dow] if dow < len(day_names_full) else str(dow)
                st.write(f"**{name}** — ER: {daily_er[dow]:.4f}")

        with col3:
            st.subheader(RU["frequency_stats"])
            total_posts = len(df)
            date_range = (df["posted_at"].max() - df["posted_at"].min()).days or 1
            posts_per_week = total_posts / (date_range / 7) if date_range > 0 else 0
            st.metric(RU["total_posts"], total_posts)
            st.metric(RU["posts_per_week"], f"{posts_per_week:.1f}")
            st.metric(RU["period_days"], date_range)

        st.divider()

        # ── Частота по аккаунтам ──
        st.subheader(RU["freq_by_account"])
        account_freq = (
            df.groupby("username")
            .agg(
                posts=("id", "count"),
                first_post=("posted_at", "min"),
                last_post=("posted_at", "max"),
            )
            .reset_index()
        )
        account_freq["days_active"] = (account_freq["last_post"] - account_freq["first_post"]).dt.days.clip(lower=1)
        account_freq["posts_per_week"] = (account_freq["posts"] / account_freq["days_active"] * 7).round(1)

        fig_freq = px.bar(
            account_freq.sort_values("posts_per_week", ascending=False),
            x="username",
            y="posts_per_week",
            title=RU["posts_per_week_chart"],
            color="posts_per_week",
            color_continuous_scale="Blues",
        )
        fig_freq.update_layout(height=380, showlegend=False)
        st.plotly_chart(fig_freq, use_container_width=True)

    finally:
        session.close()


render()
