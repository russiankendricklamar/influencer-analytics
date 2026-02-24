import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from influencer_analytics.db.models import Account, Post


class AccountComparator:
    def __init__(self, session: Session) -> None:
        self._session = session

    def compare(self, platform: str | None = None) -> pd.DataFrame:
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
                func.avg(Post.view_count).label("avg_views"),
                func.avg(Post.share_count).label("avg_shares"),
                func.sum(Post.like_count).label("total_likes"),
                func.sum(Post.view_count).label("total_views"),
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
            return {"error": "Нет данных для сравнения"}

        own_data = comparison[comparison["username"] == own_username]
        competitors = comparison[comparison["username"] != own_username]

        if own_data.empty:
            return {"error": f"Аккаунт @{own_username} не найден"}

        own_row = own_data.iloc[0]

        if competitors.empty:
            return {"error": "Нет данных по конкурентам"}

        comp_avg = competitors.mean(numeric_only=True)

        metrics = [
            "avg_engagement_rate", "avg_likes", "avg_comments",
            "avg_views", "avg_shares", "total_posts",
        ]

        gaps = {}
        for metric in metrics:
            own_val = own_row.get(metric, 0) or 0
            comp_val = comp_avg.get(metric, 0) or 0
            if comp_val > 0:
                gap_pct = round((own_val / comp_val - 1) * 100, 1)
            else:
                gap_pct = 0

            # Ранг среди всех
            rank = 1
            total = len(comparison)
            if metric in comparison.columns:
                sorted_vals = comparison[metric].sort_values(ascending=False)
                positions = sorted_vals.reset_index(drop=True)
                for idx, val in positions.items():
                    if comparison.iloc[idx]["username"] == own_username:
                        rank = idx + 1
                        break

            gaps[metric] = {
                "your_value": round(float(own_val), 4),
                "competitor_avg": round(float(comp_val), 4),
                "gap_percent": gap_pct,
                "rank": rank,
                "total_accounts": total,
            }

        return gaps

    def get_account_rank(self, username: str, platform: str) -> dict:
        """Позиция аккаунта по каждой метрике среди всех."""
        comparison = self.compare(platform=platform)
        if comparison.empty:
            return {}

        ranks = {}
        metrics = ["avg_engagement_rate", "avg_likes", "avg_comments", "avg_views", "total_posts"]
        for metric in metrics:
            if metric not in comparison.columns:
                continue
            sorted_df = comparison.sort_values(metric, ascending=False).reset_index(drop=True)
            position = sorted_df[sorted_df["username"] == username].index
            if len(position) > 0:
                ranks[metric] = {
                    "rank": int(position[0]) + 1,
                    "total": len(sorted_df),
                }

        return ranks
