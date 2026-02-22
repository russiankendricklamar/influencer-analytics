import pandas as pd
from sqlalchemy.orm import Session

from influencer_analytics.db.models import Account, Post


class AccountComparator:
    def __init__(self, session: Session) -> None:
        self._session = session

    def compare(self, platform: str | None = None) -> pd.DataFrame:
        from sqlalchemy import func, select

        stmt = (
            select(
                Account.username,
                Account.platform,
                Account.account_type,
                Account.follower_count,
                func.count(Post.id).label("total_posts"),
                func.avg(Post.engagement_rate).label("avg_engagement_rate"),
                func.avg(Post.like_count).label("avg_likes"),
                func.avg(Post.comment_count).label("avg_comments"),
            )
            .join(Post, Account.id == Post.account_id)
            .group_by(Account.id)
        )

        if platform:
            stmt = stmt.where(Account.platform == platform)

        stmt = stmt.order_by(func.avg(Post.engagement_rate).desc())

        result = self._session.execute(stmt)
        rows = [row._asdict() for row in result]

        return pd.DataFrame(rows)

    def gap_analysis(self, own_username: str, platform: str) -> dict:
        comparison = self.compare(platform=platform)
        if comparison.empty:
            return {"error": "No data for comparison"}

        own_data = comparison[comparison["username"] == own_username]
        competitors = comparison[comparison["account_type"] == "competitor"]

        if own_data.empty:
            return {"error": f"Account {own_username} not found"}

        own_row = own_data.iloc[0]
        comp_avg = competitors.mean(numeric_only=True)

        gaps = {}
        for metric in ["avg_engagement_rate", "avg_likes", "avg_comments", "follower_count"]:
            own_val = own_row.get(metric, 0) or 0
            comp_val = comp_avg.get(metric, 0) or 0
            if comp_val > 0:
                gap_pct = round((own_val / comp_val - 1) * 100, 1)
            else:
                gap_pct = 0
            gaps[metric] = {
                "your_value": round(float(own_val), 4),
                "competitor_avg": round(float(comp_val), 4),
                "gap_percent": gap_pct,
            }

        return gaps
