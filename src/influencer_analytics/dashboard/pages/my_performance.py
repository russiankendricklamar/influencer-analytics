import streamlit as st

from influencer_analytics.dashboard.data import load_accounts, load_comparison


def render() -> None:
    st.title("My Performance")

    platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"], key="perf_platform")
    accounts_df = load_accounts(platform=platform, account_type="own")

    if accounts_df.empty:
        st.warning("No own accounts configured.")
        return

    usernames = sorted(accounts_df["username"].tolist())
    selected = st.selectbox("Select your account", usernames, format_func=lambda u: f"@{u}")

    if selected:
        comparison = load_comparison(platform)
        if comparison.empty:
            st.info("Нет данных для сравнения")
            return
        own = comparison[comparison["username"] == selected]
        competitors = comparison[comparison["username"] != selected]
        if own.empty:
            st.info(f"@{selected} не найден")
            return
        own_row = own.iloc[0]
        comp_avg = competitors.mean(numeric_only=True) if not competitors.empty else own_row

        st.subheader("Gap Analysis vs Competitors")
        for metric in ["avg_engagement_rate", "avg_likes", "avg_comments", "avg_views", "avg_shares", "total_posts"]:
            col1, col2, col3 = st.columns(3)
            label = metric.replace("_", " ").title()
            own_val = float(own_row.get(metric, 0) or 0)
            comp_val = float(comp_avg.get(metric, 0) or 0)
            col1.metric(label, f"{own_val:.4f}")
            col2.metric("Competitor Avg", f"{comp_val:.4f}")
            gap = round((own_val / comp_val - 1) * 100, 1) if comp_val > 0 else 0
            delta_color = "normal" if gap >= 0 else "inverse"
            col3.metric("Gap", f"{gap:+.1f}%", delta_color=delta_color)
