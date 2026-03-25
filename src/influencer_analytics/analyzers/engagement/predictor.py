from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import joblib
import numpy as np
import pandas as pd
import structlog
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score
from sklearn.model_selection import TimeSeriesSplit, cross_val_score

if TYPE_CHECKING:
    from sklearn.decomposition import PCA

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
        self._log_transform: bool = True
        self._pca: PCA | None = None

    def train(self, df: pd.DataFrame, target: str = "engagement_rate") -> dict:
        if df.empty or target not in df.columns:
            return {"error": "No data available for training"}

        feature_cols = [c for c in df.columns if c != target and not c.startswith("_")]
        self._feature_columns = feature_cols

        X = df[feature_cols].astype(float)
        y_raw = df[target].astype(float)

        # Log-transform target for better distribution
        y = np.log1p(y_raw)

        n_splits = min(5, max(2, len(df) // 10))
        tscv = TimeSeriesSplit(n_splits=n_splits)
        cv_scores = cross_val_score(
            self._model, X, y, cv=tscv, scoring="neg_mean_absolute_error"
        )

        self._model.fit(X, y)

        # Out-of-fold predictions (manual loop for TimeSeriesSplit compatibility)
        oof_indices = []
        oof_preds = []
        for train_idx, test_idx in tscv.split(X):
            fold_model = xgb.XGBRegressor(**self._model.get_params())
            fold_model.fit(X.iloc[train_idx], y.iloc[train_idx])
            oof_preds.append(fold_model.predict(X.iloc[test_idx]))
            oof_indices.append(test_idx)
        all_test_idx = np.concatenate(oof_indices)
        all_test_pred = np.maximum(np.expm1(np.concatenate(oof_preds)), 0.0)
        all_test_true = y_raw.iloc[all_test_idx]

        r2 = float(r2_score(all_test_true, all_test_pred))
        mae = float(mean_absolute_error(all_test_true, all_test_pred))
        mape = float(mean_absolute_percentage_error(all_test_true + 1e-8, all_test_pred + 1e-8))

        importance = dict(zip(feature_cols, self._model.feature_importances_))
        top_features = dict(sorted(importance.items(), key=lambda x: -x[1])[:15])

        # Per-tier metrics
        tier_metrics = self._compute_tier_metrics(df, feature_cols, y_raw)

        logger.info(
            "model_trained",
            r2=r2,
            cv_mae_log=float(-np.mean(cv_scores)),
            mae=mae,
            mape=mape,
            n_samples=len(df),
            n_features=len(feature_cols),
        )

        return {
            "r2": r2,
            "mae": mae,
            "mape": mape,
            "cv_mae_log": float(-np.mean(cv_scores)),
            "cv_mae_log_std": float(np.std(cv_scores)),
            "top_features": top_features,
            "n_samples": len(df),
            "n_features": len(feature_cols),
            "tier_metrics": tier_metrics,
        }

    def tune_and_train(self, df: pd.DataFrame, target: str = "engagement_rate") -> dict:
        """Train with Optuna hyperparameter optimization."""
        import optuna

        optuna.logging.set_verbosity(optuna.logging.WARNING)

        if df.empty or target not in df.columns:
            return {"error": "No data available for training"}

        feature_cols = [c for c in df.columns if c != target and not c.startswith("_")]
        self._feature_columns = feature_cols

        X = df[feature_cols].astype(float)
        y_raw = df[target].astype(float)
        y = np.log1p(y_raw)

        n_splits = min(5, max(2, len(df) // 10))
        tscv = TimeSeriesSplit(n_splits=n_splits)

        def objective(trial: optuna.Trial) -> float:
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 100, 800),
                "max_depth": trial.suggest_int("max_depth", 3, 8),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
                "subsample": trial.suggest_float("subsample", 0.6, 1.0),
                "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
                "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
                "gamma": trial.suggest_float("gamma", 0.0, 1.0),
                "reg_alpha": trial.suggest_float("reg_alpha", 1e-8, 10.0, log=True),
                "reg_lambda": trial.suggest_float("reg_lambda", 1e-8, 10.0, log=True),
                "random_state": 42,
            }
            model = xgb.XGBRegressor(**params)
            scores = cross_val_score(
                model, X, y, cv=tscv, scoring="neg_mean_absolute_error"
            )
            return float(-np.mean(scores))

        logger.info("optuna_tuning_started", n_trials=50, n_splits=n_splits)
        study = optuna.create_study(direction="minimize")
        study.optimize(objective, n_trials=50, show_progress_bar=False)

        best_params = {**study.best_params, "random_state": 42}
        logger.info("optuna_best_params", params=best_params, best_cv_mae=study.best_value)

        self._model = xgb.XGBRegressor(**best_params)
        self._model.fit(X, y)

        # Out-of-fold predictions (manual loop for TimeSeriesSplit compatibility)
        oof_indices = []
        oof_preds = []
        for train_idx, test_idx in tscv.split(X):
            fold_model = xgb.XGBRegressor(**best_params)
            fold_model.fit(X.iloc[train_idx], y.iloc[train_idx])
            oof_preds.append(fold_model.predict(X.iloc[test_idx]))
            oof_indices.append(test_idx)
        all_test_idx = np.concatenate(oof_indices)
        all_test_pred = np.maximum(np.expm1(np.concatenate(oof_preds)), 0.0)
        all_test_true = y_raw.iloc[all_test_idx]

        r2 = float(r2_score(all_test_true, all_test_pred))
        mae = float(mean_absolute_error(all_test_true, all_test_pred))
        mape = float(mean_absolute_percentage_error(all_test_true + 1e-8, all_test_pred + 1e-8))

        importance = dict(zip(feature_cols, self._model.feature_importances_))
        top_features = dict(sorted(importance.items(), key=lambda x: -x[1])[:15])

        tier_metrics = self._compute_tier_metrics(df, feature_cols, y_raw)

        logger.info(
            "model_tuned_and_trained",
            r2=r2,
            mae=mae,
            mape=mape,
            n_samples=len(df),
            n_features=len(feature_cols),
        )

        return {
            "r2": r2,
            "mae": mae,
            "mape": mape,
            "best_cv_mae_log": study.best_value,
            "best_params": best_params,
            "top_features": top_features,
            "n_samples": len(df),
            "n_features": len(feature_cols),
            "n_trials": len(study.trials),
            "tier_metrics": tier_metrics,
        }

    def _compute_tier_metrics(
        self, df: pd.DataFrame, feature_cols: list[str], y_raw: pd.Series
    ) -> dict:
        """Compute R² and MAE per follower tier."""
        tier_cols = [c for c in df.columns if c.startswith("follower_tier_")]
        if not tier_cols:
            return {}

        X = df[feature_cols].astype(float)
        y_pred = np.maximum(np.expm1(self._model.predict(X)), 0.0)

        metrics = {}
        # Non-reference tier (rows where all tier dummies are 0 = first tier / drop_first)
        for col in tier_cols:
            tier_name = col.replace("follower_tier_", "")
            mask = df[col].astype(bool)
            n = int(mask.sum())
            if n < 10:
                metrics[tier_name] = {"n": n, "note": "too few samples"}
                continue
            tier_r2 = float(r2_score(y_raw[mask], y_pred[mask]))
            tier_mae = float(mean_absolute_error(y_raw[mask], y_pred[mask]))
            metrics[tier_name] = {"r2": tier_r2, "mae": tier_mae, "n": n}

        return metrics

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        X = df[self._feature_columns].astype(float)
        y_pred_log = self._model.predict(X)
        if self._log_transform:
            return np.maximum(np.expm1(y_pred_log), 0.0)
        return y_pred_log

    def save(self, path: Path, pca: PCA | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "model": self._model,
                "features": self._feature_columns,
                "log_transform": self._log_transform,
                "pca": pca,
            },
            path,
        )
        logger.info("model_saved", path=str(path))

    @classmethod
    def load(cls, path: Path) -> "EngagementPredictor":
        data = joblib.load(path)
        predictor = cls()
        predictor._model = data["model"]
        predictor._feature_columns = data["features"]
        # Backward compat: old models may not have these keys
        if "log_transform" not in data:
            logger.warning(
                "loading_legacy_model",
                path=str(path),
                note="Defaulting log_transform=False. Retrain for log-transform.",
            )
        predictor._log_transform = data.get("log_transform", False)
        predictor._pca = data.get("pca")
        return predictor
