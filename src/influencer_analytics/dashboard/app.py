import streamlit as st

st.set_page_config(
    page_title="Аналитика AI-инфлюенсеров",
    page_icon="📊",
    layout="wide",
)

# ── Platform selector ──
if "platform" not in st.session_state:
    st.session_state.platform = "tiktok"


def _set_platform():
    st.session_state.platform = st.session_state._plat


st.sidebar.title("Аналитика AI-инфлюенсеров")
st.sidebar.selectbox(
    "Платформа",
    ["tiktok", "youtube", "instagram"],
    index=["tiktok", "youtube", "instagram"].index(st.session_state.platform),
    key="_plat",
    on_change=_set_platform,
)

# ── Pages via st.navigation ──
overview_page = st.Page(
    "pages/overview.py", title="Обзор", icon="📊", default=True,
)
engagement_page = st.Page(
    "pages/engagement.py", title="Вовлечённость", icon="💡",
)
content_page = st.Page(
    "pages/content.py", title="Контент", icon="📝",
)
temporal_page = st.Page(
    "pages/temporal.py", title="Паттерны постинга", icon="🕐",
)
my_account_page = st.Page(
    "pages/my_account.py", title="Мой аккаунт", icon="👤",
)
strategy_page = st.Page(
    "pages/strategy_page.py", title="Стратегия", icon="🎯",
)

pg = st.navigation([
    overview_page,
    engagement_page,
    content_page,
    temporal_page,
    my_account_page,
    strategy_page,
])
pg.run()
