from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import structlog
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit, cross_val_score

logger = structlog.get_logger()


class EngagementPredictor:
    def __init__(self) -> None:
        self._model = xgb.XGBRegressor(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
        )
        self._feature_columns: list[str] = []

    def train(self, df: pd.DataFrame, target: str = "engagement_rate") -> dict:
        if df.empty or target not in df.columns:
            return {"error": "No data available for training"}

        feature_cols = [c for c in df.columns if c != target]
        self._feature_columns = feature_cols

        X = df[feature_cols].astype(float)
        y = df[target]

        n_splits = min(5, max(2, len(df) // 10))
        tscv = TimeSeriesSplit(n_splits=n_splits)
        cv_scores = cross_val_score(
            self._model, X, y, cv=tscv, scoring="neg_mean_absolute_error"
        )

        self._model.fit(X, y)

        importance = dict(zip(feature_cols, self._model.feature_importances_))
        top_features = dict(sorted(importance.items(), key=lambda x: -x[1])[:15])

        logger.info(
            "model_trained",
            cv_mae=float(-np.mean(cv_scores)),
            n_samples=len(df),
            n_features=len(feature_cols),
        )

        return {
            "cv_mae": float(-np.mean(cv_scores)),
            "cv_mae_std": float(np.std(cv_scores)),
            "top_features": top_features,
            "n_samples": len(df),
            "n_features": len(feature_cols),
        }

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self._model.predict(df[self._feature_columns].astype(float))

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {"model": self._model, "features": self._feature_columns},
            path,
        )
        logger.info("model_saved", path=str(path))

    @classmethod
    def load(cls, path: Path) -> "EngagementPredictor":
        data = joblib.load(path)
        predictor = cls()
        predictor._model = data["model"]
        predictor._feature_columns = data["features"]
        return predictor
