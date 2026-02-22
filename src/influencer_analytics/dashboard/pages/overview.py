import streamlit as st

from influencer_analytics.config import get_settings
from influencer_analytics.db.engine import get_session
from influencer_analytics.db.repositories.account_repo import AccountRepository
from influencer_analytics.strategy.comparator import AccountComparator


def render() -> None:
    st.title("Overview")

    session = get_session()
    try:
        account_repo = AccountRepository(session)
        comparator = AccountComparator(session)

        platform = st.sidebar.selectbox("Platform", ["instagram", "tiktok", "youtube"])

        own_accounts = account_repo.find_all(platform=platform, account_type="own")
        if own_accounts:
            st.subheader("Your Accounts")
            for acc in own_accounts:
                col1, col2, col3 = st.columns(3)
                col1.metric("Account", f"@{acc.username}")
                col2.metric("Followers", f"{acc.follower_count:,}" if acc.follower_count else "N/A")
                col3.metric("Posts", acc.post_count or "N/A")
            st.divider()

        st.subheader("Competitor Comparison")
        comparison_df = comparator.compare(platform=platform)

        if not comparison_df.empty:
            st.dataframe(
                comparison_df.style.format({
                    "avg_engagement_rate": "{:.4f}",
                    "avg_likes": "{:.0f}",
                    "avg_comments": "{:.0f}",
                    "follower_count": "{:,.0f}",
                }),
                use_container_width=True,
            )
        else:
            st.info("No data yet. Run `ia collect` to start collecting data.")
    finally:
        session.close()
