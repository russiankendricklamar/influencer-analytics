import streamlit as st

st.set_page_config(
    page_title="AI Influencer Analytics",
    page_icon="📊",
    layout="wide",
)

st.sidebar.title("AI Influencer Analytics")

page = st.sidebar.radio(
    "Navigate",
    [
        "Overview",
        "My Performance",
        "Engagement",
        "Content Analysis",
        "Posting Patterns",
        "Strategy",
    ],
)

if page == "Overview":
    from influencer_analytics.dashboard.pages.overview import render
    render()
elif page == "My Performance":
    from influencer_analytics.dashboard.pages.my_performance import render
    render()
elif page == "Engagement":
    from influencer_analytics.dashboard.pages.engagement import render
    render()
elif page == "Content Analysis":
    from influencer_analytics.dashboard.pages.content import render
    render()
elif page == "Posting Patterns":
    from influencer_analytics.dashboard.pages.temporal import render
    render()
elif page == "Strategy":
    from influencer_analytics.dashboard.pages.strategy_page import render
    render()
