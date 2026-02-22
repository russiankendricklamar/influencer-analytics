import numpy as np
import pandas as pd


class PostingPatternAnalyzer:
    def analyze(self, posts_df: pd.DataFrame) -> dict:
        if posts_df.empty or "posted_at" not in posts_df.columns:
            return {"error": "No posting data available"}

        df = posts_df.copy()
        df["posted_at"] = pd.to_datetime(df["posted_at"])
        df["hour"] = df["posted_at"].dt.hour
        df["day_of_week"] = df["posted_at"].dt.dayofweek
        df["day_name"] = df["posted_at"].dt.day_name()

        frequency_heatmap = self._build_heatmap(df)
        engagement_heatmap = self._build_engagement_heatmap(df)
        optimal_times = self._find_optimal_times(df)
        posting_frequency = self._analyze_frequency(df)

        return {
            "frequency_heatmap": frequency_heatmap,
            "engagement_heatmap": engagement_heatmap,
            "optimal_posting_times": optimal_times,
            "posting_frequency": posting_frequency,
        }

    @staticmethod
    def _build_heatmap(df: pd.DataFrame) -> dict:
        heatmap = df.groupby(["day_of_week", "hour"]).size().reset_index(name="count")
        return {
            "data": heatmap.to_dict(orient="records"),
        }

    @staticmethod
    def _build_engagement_heatmap(df: pd.DataFrame) -> dict:
        if "engagement_rate" not in df.columns:
            return {"data": []}

        heatmap = (
            df.groupby(["day_of_week", "hour"])["engagement_rate"]
            .mean()
            .reset_index()
        )
        return {
            "data": heatmap.to_dict(orient="records"),
        }

    @staticmethod
    def _find_optimal_times(df: pd.DataFrame) -> dict:
        if "engagement_rate" not in df.columns:
            return {}

        day_names = [
            "Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday",
        ]

        optimal = {}
        for day_idx, day_name in enumerate(day_names):
            day_data = df[df["day_of_week"] == day_idx]
            if day_data.empty:
                continue
            hourly = day_data.groupby("hour")["engagement_rate"].mean()
            if not hourly.empty:
                top_hours = hourly.nlargest(3).index.tolist()
                optimal[day_name] = top_hours

        return optimal

    @staticmethod
    def _analyze_frequency(df: pd.DataFrame) -> dict:
        df_sorted = df.sort_values("posted_at")
        if len(df_sorted) < 2:
            return {"avg_posts_per_week": 0}

        date_range = (
            df_sorted["posted_at"].max() - df_sorted["posted_at"].min()
        ).days

        weeks = max(date_range / 7, 1)
        avg_per_week = round(len(df_sorted) / weeks, 1)

        gaps = df_sorted["posted_at"].diff().dropna()
        avg_gap_hours = round(gaps.dt.total_seconds().mean() / 3600, 1)

        return {
            "avg_posts_per_week": avg_per_week,
            "avg_gap_hours": avg_gap_hours,
            "total_posts": len(df_sorted),
            "date_range_days": date_range,
        }
