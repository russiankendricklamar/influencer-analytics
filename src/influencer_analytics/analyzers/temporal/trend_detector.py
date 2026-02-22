import pandas as pd
import structlog

logger = structlog.get_logger()


class TrendDetector:
    def detect_engagement_trend(self, posts_df: pd.DataFrame) -> dict:
        if posts_df.empty or "engagement_rate" not in posts_df.columns:
            return {"error": "Insufficient data for trend detection"}

        df = posts_df.copy()
        df["posted_at"] = pd.to_datetime(df["posted_at"])
        df = df.sort_values("posted_at")

        try:
            from prophet import Prophet

            prophet_df = df[["posted_at", "engagement_rate"]].rename(
                columns={"posted_at": "ds", "engagement_rate": "y"}
            )
            prophet_df = prophet_df.dropna()

            if len(prophet_df) < 10:
                return self._simple_trend(df)

            model = Prophet(
                yearly_seasonality=False,
                weekly_seasonality=True,
                daily_seasonality=False,
                changepoint_prior_scale=0.1,
            )
            model.fit(prophet_df)

            future = model.make_future_dataframe(periods=30)
            forecast = model.predict(future)

            trend_direction = "growing" if forecast["trend"].iloc[-1] > forecast["trend"].iloc[0] else "declining"

            return {
                "trend_direction": trend_direction,
                "forecast_30d": forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]]
                .tail(30)
                .to_dict(orient="records"),
                "weekly_seasonality": self._extract_weekly_pattern(model),
            }

        except Exception as e:
            logger.warning("prophet_failed", error=str(e))
            return self._simple_trend(df)

    @staticmethod
    def _simple_trend(df: pd.DataFrame) -> dict:
        n = len(df)
        if n < 4:
            return {"trend_direction": "insufficient_data"}

        half = n // 2
        first_half_avg = df["engagement_rate"].iloc[:half].mean()
        second_half_avg = df["engagement_rate"].iloc[half:].mean()

        if second_half_avg > first_half_avg * 1.05:
            direction = "growing"
        elif second_half_avg < first_half_avg * 0.95:
            direction = "declining"
        else:
            direction = "stable"

        return {
            "trend_direction": direction,
            "first_half_avg": round(first_half_avg, 6),
            "second_half_avg": round(second_half_avg, 6),
            "method": "simple_comparison",
        }

    @staticmethod
    def _extract_weekly_pattern(model) -> dict:
        try:
            weekly = model.seasonalities.get("weekly")
            if weekly:
                return {"period": weekly.get("period"), "fourier_order": weekly.get("fourier_order")}
        except Exception:
            pass
        return {}
