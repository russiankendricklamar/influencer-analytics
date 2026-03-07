"""Dashboard data loading via Supabase REST API (PostgREST).

Bypasses SQLAlchemy which hangs through Clash Verge + Supavisor.
"""

from __future__ import annotations

import pandas as pd
import requests
import streamlit as st

from influencer_analytics.config import get_settings


def _headers() -> dict[str, str]:
    s = get_settings()
    return {
        "apikey": s.supabase_anon_key,
        "Authorization": f"Bearer {s.supabase_anon_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


def _rest_url() -> str:
    return f"{get_settings().supabase_url}/rest/v1"


def _get(table: str, params: dict | None = None) -> list[dict]:
    """Fetch all rows from PostgREST with automatic pagination."""
    url = f"{_rest_url()}/{table}"
    page_size = 1000
    offset = 0
    all_rows: list[dict] = []
    p = dict(params or {})
    p["limit"] = str(page_size)

    while True:
        p["offset"] = str(offset)
        resp = requests.get(url, headers=_headers(), params=p, timeout=15)
        resp.raise_for_status()
        rows = resp.json()
        all_rows.extend(rows)
        if len(rows) < page_size:
            break
        offset += page_size

    return all_rows


# ── Cached loaders ──────────────────────────────────────────


@st.cache_data(ttl=300)
def load_posts(platform: str | None = None) -> pd.DataFrame:
    """Load posts joined with account info."""
    params = {
        "select": (
            "id,account_id,platform_post_id,post_type,caption,hashtags,mentions,"
            "like_count,comment_count,share_count,view_count,save_count,"
            "engagement_rate,posted_at,duration_seconds,"
            "accounts(username,platform,follower_count)"
        ),
        "order": "posted_at.asc",
        "limit": "10000",
    }
    if platform:
        params["accounts.platform"] = f"eq.{platform}"

    rows = _get("posts", params)

    records = []
    for r in rows:
        acct = r.pop("accounts", None)
        if acct is None:
            continue
        # PostgREST returns embedded as object (to-one FK)
        if isinstance(acct, list):
            acct = acct[0] if acct else {}
        # Skip rows where platform filter didn't match
        if platform and acct.get("platform") != platform:
            continue
        r["username"] = acct.get("username")
        r["platform"] = acct.get("platform")
        r["follower_count"] = acct.get("follower_count")
        records.append(r)

    return pd.DataFrame(records) if records else pd.DataFrame()


@st.cache_data(ttl=300)
def load_analyses(platform: str | None = None) -> pd.DataFrame:
    """Load post analyses."""
    params = {
        "select": (
            "id,post_id,sentiment_score,sentiment_label,topics,"
            "caption_length,emoji_count,question_count,cta_detected,"
            "dominant_colors,visual_style,content_category,"
            "posts!inner(accounts!inner(platform))"
        ),
        "limit": "10000",
    }
    if platform:
        params["posts.accounts.platform"] = f"eq.{platform}"

    rows = _get("post_analyses", params)

    records = []
    for r in rows:
        r.pop("posts", None)
        records.append(r)

    return pd.DataFrame(records) if records else pd.DataFrame()


@st.cache_data(ttl=300)
def load_accounts(
    platform: str | None = None,
    account_type: str | None = None,
) -> pd.DataFrame:
    """Load accounts."""
    params = {"order": "username.asc", "limit": "1000"}
    if platform:
        params["platform"] = f"eq.{platform}"
    if account_type:
        params["account_type"] = f"eq.{account_type}"

    rows = _get("accounts", params)
    return pd.DataFrame(rows) if rows else pd.DataFrame()


@st.cache_data(ttl=300)
def load_comparison(platform: str | None = None) -> pd.DataFrame:
    """Build account comparison stats from posts data."""
    df = load_posts(platform)
    if df.empty:
        return pd.DataFrame()

    agg = (
        df.groupby("username")
        .agg(
            total_posts=("id", "count"),
            avg_engagement_rate=("engagement_rate", "mean"),
            avg_likes=("like_count", "mean"),
            avg_comments=("comment_count", "mean"),
            avg_views=("view_count", "mean"),
            avg_shares=("share_count", "mean"),
            total_likes=("like_count", "sum"),
            total_views=("view_count", "sum"),
            follower_count=("follower_count", "first"),
        )
        .reset_index()
        .sort_values("avg_engagement_rate", ascending=False)
    )
    return agg
