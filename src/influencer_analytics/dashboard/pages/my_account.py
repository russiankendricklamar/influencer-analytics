import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from influencer_analytics.config import get_settings
from influencer_analytics.dashboard.data import load_accounts, load_comparison, load_posts
from influencer_analytics.i18n import RU

METRIC_LABELS = {
    "avg_engagement_rate": "Средний ER",
    "avg_likes": "Ср. лайки",
    "avg_comments": "Ср. комменты",
    "avg_views": "Ср. просмотры",
    "avg_shares": "Ср. репосты",
    "total_posts": "Всего постов",
}


def render() -> None:
    platform = st.session_state.platform
    st.title(RU["my_account_title"].format(platform=platform.upper()))

    settings = get_settings()

    own_username = ""
    if platform == "tiktok":
        own_username = settings.own_tiktok_username

    if not own_username:
        st.warning(RU["no_own_account"])
        return

    accounts_df = load_accounts(platform=platform)
    acct_row = accounts_df[accounts_df["username"] == own_username]
    account = acct_row.iloc[0] if not acct_row.empty else None

    if True:

        # ── Карточка профиля ──
        st.subheader(RU["profile_card"])
        if account:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("@" + account.username, account.display_name or account.username)
            c2.metric(RU["followers"], f"{(account.follower_count or 0):,}")
            c3.metric(RU["following"], f"{(account.following_count or 0):,}")
            c4.metric(RU["total_posts"], f"{(account.post_count or 0):,}")
        else:
            st.info(f"Аккаунт @{own_username} ещё не собран. Запустите `poetry run ia collect -p {platform}`.")

        st.divider()

        # ── Gap Analysis ──
        st.subheader(RU["gap_analysis"])
        comparison = load_comparison(platform)
        gaps = _gap_analysis(comparison, own_username)

        if "error" in gaps:
            st.info(gaps["error"])
        else:
            for metric, data in gaps.items():
                label = METRIC_LABELS.get(metric, metric.replace("_", " ").title())
                col1, col2, col3, col4 = st.columns(4)

                col1.metric(label, f"{data['your_value']:.4f}")
                col2.metric(RU["competitor_avg"], f"{data['competitor_avg']:.4f}")

                gap = data["gap_percent"]
                delta_color = "normal" if gap >= 0 else "inverse"
                col3.metric(RU["gap"], f"{gap:+.1f}%", delta_color=delta_color)

                col4.metric(
                    RU["rank_among_all"],
                    f"{data['rank']}/{data['total_accounts']}",
                )

        st.divider()

        # ── ER тренд ──
        df = load_posts(platform=platform)
        own_df = df[df["username"] == own_username].copy()

        if not own_df.empty:
            own_df["posted_at"] = pd.to_datetime(own_df["posted_at"])
            own_df = own_df.sort_values("posted_at")

            st.subheader(RU["er_trend"])
            fig_trend = px.scatter(
                own_df,
                x="posted_at",
                y="engagement_rate",
                title=f"Engagement Rate @{own_username}",
                trendline="lowess",
                opacity=0.7,
            )
            fig_trend.update_layout(height=400)
            st.plotly_chart(fig_trend, use_container_width=True)

            st.divider()

            # ── Сравнительная диаграмма ER ──
            all_er = df.groupby("username")["engagement_rate"].mean().sort_values(ascending=False).reset_index()
            all_er.columns = ["username", "avg_er"]
            all_er["is_own"] = all_er["username"] == own_username

            fig_compare = px.bar(
                all_er,
                x="username",
                y="avg_er",
                color="is_own",
                color_discrete_map={True: "#e74c3c", False: "#3498db"},
                title="Средний ER: вы vs конкуренты",
            )
            fig_compare.update_layout(height=380, showlegend=False)
            st.plotly_chart(fig_compare, use_container_width=True)

            st.divider()

            # ── Лучшие и худшие посты ──
            col_best, col_worst = st.columns(2)

            display_cols = ["posted_at", "like_count", "comment_count", "engagement_rate", "caption"]
            if platform == "tiktok":
                display_cols.insert(3, "view_count")

            available = [c for c in display_cols if c in own_df.columns]

            with col_best:
                st.subheader(RU["best_posts"])
                top5 = own_df.nlargest(5, "engagement_rate")[available].copy()
                if "caption" in top5.columns:
                    top5["caption"] = top5["caption"].str[:80]
                st.dataframe(top5, use_container_width=True, hide_index=True)

            with col_worst:
                st.subheader(RU["worst_posts"])
                bottom5 = own_df.nsmallest(5, "engagement_rate")[available].copy()
                if "caption" in bottom5.columns:
                    bottom5["caption"] = bottom5["caption"].str[:80]
                st.dataframe(bottom5, use_container_width=True, hide_index=True)

        else:
            st.info(f"Нет постов @{own_username}. Запустите сбор данных.")



def _gap_analysis(comparison, own_username):
    if comparison.empty:
        return {"error": "Нет данных для сравнения"}
    own_data = comparison[comparison["username"] == own_username]
    competitors = comparison[comparison["username"] != own_username]
    if own_data.empty:
        return {"error": f"Аккаунт @{own_username} не найден"}
    if competitors.empty:
        return {"error": "Нет данных по конкурентам"}
    own_row = own_data.iloc[0]
    comp_avg = competitors.mean(numeric_only=True)
    metrics = ["avg_engagement_rate", "avg_likes", "avg_comments", "avg_views", "avg_shares", "total_posts"]
    gaps = {}
    for m in metrics:
        own_val = own_row.get(m, 0) or 0
        comp_val = comp_avg.get(m, 0) or 0
        gap_pct = round((own_val / comp_val - 1) * 100, 1) if comp_val > 0 else 0
        sorted_df = comparison.sort_values(m, ascending=False).reset_index(drop=True)
        pos = sorted_df[sorted_df["username"] == own_username].index
        rank = int(pos[0]) + 1 if len(pos) > 0 else 1
        gaps[m] = {"your_value": round(float(own_val), 4), "competitor_avg": round(float(comp_val), 4), "gap_percent": gap_pct, "rank": rank, "total_accounts": len(comparison)}
    return gaps


render()
