import streamlit as st

from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.account_repo import AccountRepository
from influencer_analytics.strategy.comparator import AccountComparator


def render() -> None:
    st.title("My Performance")

    session = get_session()
    try:
        account_repo = AccountRepository(session)
        comparator = AccountComparator(session)

        platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"], key="perf_platform")
        own_accounts = account_repo.find_all(platform=platform, account_type="own")

        if not own_accounts:
            st.warning(
                "No own accounts configured. "
                "Add your account: `ia add-account -p instagram -u your_username --type own`"
            )
            return

        selected_account = st.selectbox(
            "Select your account",
            own_accounts,
            format_func=lambda a: f"@{a.username}",
        )

        if selected_account:
            gaps = comparator.gap_analysis(selected_account.username, platform)

            if "error" in gaps:
                st.info(gaps["error"])
                return

            st.subheader("Gap Analysis vs Competitors")

            for metric, data in gaps.items():
                col1, col2, col3 = st.columns(3)
                label = metric.replace("_", " ").title()
                col1.metric(label, f"{data['your_value']:.4f}")
                col2.metric("Competitor Avg", f"{data['competitor_avg']:.4f}")

                gap = data["gap_percent"]
                delta_color = "normal" if gap >= 0 else "inverse"
                col3.metric("Gap", f"{gap:+.1f}%", delta_color=delta_color)
    finally:
        session.close()
