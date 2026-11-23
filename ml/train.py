"""Train and honestly evaluate next-lap pace models.  Run: python -m ml.train"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from ml.features import FEATURES, build_dataset

MODELS = Path(__file__).parent / "models"
SEED = 7


def make_xgb() -> XGBRegressor:
    return XGBRegressor(n_estimators=250, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                        min_child_weight=5, reg_lambda=2.0, random_state=SEED, n_jobs=2)


def make_ridge():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=10.0))


def _m(y: np.ndarray, p: np.ndarray, prev: np.ndarray, lap: np.ndarray) -> dict:
    e = p - y
    return {"mae_delta_s": float(np.mean(np.abs(e))), "rmse_delta_s": float(np.sqrt(np.mean(e ** 2))),
            "mae_lap_time_s": float(np.mean(np.abs(prev + p - lap))), "n": int(len(y))}


def evaluate(df: pd.DataFrame, n_splits: int = 5) -> dict:
    """Leave-sessions-out CV: each test fold contains races the model never trained on."""
    X, y, groups = df[FEATURES], df["delta_s"].values, df["session_key"]
    oof = {"previous_lap": np.zeros(len(df)), "ridge": np.zeros(len(df)), "xgboost": np.zeros(len(df))}
    for tr, te in GroupKFold(n_splits=n_splits).split(X, y, groups):
        oof["ridge"][te] = make_ridge().fit(X.iloc[tr], y[tr]).predict(X.iloc[te])
        oof["xgboost"][te] = make_xgb().fit(X.iloc[tr], y[tr]).predict(X.iloc[te])
    prev, lap = df["prev_lap_time_s"].values, df["lap_time_s"].values
    res = {k: _m(y, v, prev, lap) for k, v in oof.items()}
    by = {}
    for c in ("compound_soft", "compound_medium", "compound_hard"):
        mask = (df[c] == 1).values
        if mask.sum() >= 30:
            by[c.replace("compound_", "")] = {
                "n": int(mask.sum()), "xgboost_mae_s": float(np.mean(np.abs(oof["xgboost"][mask] - y[mask]))),
                "previous_lap_mae_s": float(np.mean(np.abs(y[mask])))}
    res["by_compound"] = by
    res["improvement_over_previous_lap_mae_s"] = res["previous_lap"]["mae_delta_s"] - res["xgboost"]["mae_delta_s"]
    return res


def main(root: str = "data/sample") -> dict:
    keys = sorted(int(p.name) for p in Path(root).iterdir() if p.is_dir() and (p / "laps.json").exists())
    df = build_dataset(keys, root)
    cv = evaluate(df)
    model = make_xgb().fit(df[FEATURES], df["delta_s"])
    sv = shap.TreeExplainer(model).shap_values(df[FEATURES])
    imp = dict(sorted(zip(FEATURES, np.abs(sv).mean(axis=0).astype(float).tolist()), key=lambda kv: -kv[1]))
    MODELS.mkdir(exist_ok=True)
    joblib.dump(model, MODELS / "xgb_next_lap.joblib")
    report = {
        "task": "Predict next clean lap time as a delta from the driver's previous clean lap",
        "data": {"sessions": len(keys), "rows": int(len(df)), "drivers": int(df["driver"].nunique()),
                 "source": "OpenF1 2024 race sessions (data/sample)"},
        "validation": "5-fold GroupKFold grouped by session (unseen races in every test fold)",
        "features": FEATURES, "cv": cv, "shap_mean_abs": imp, "seed": SEED,
        "limitations": [
            "Only clean green-flag laps whose previous lap is also clean are modelled; traffic and mistakes are noise.",
            "Tyre age and fuel burn are collinear, so the model cannot separate them.",
            "No driver or car identity: it predicts the change in pace, not absolute pace.",
            "Trained on 2024 races only; regulation changes will degrade accuracy.",
        ],
    }
    (MODELS / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    r = main(*sys.argv[1:2])
    print(json.dumps(r["data"])); print(json.dumps(r["cv"], indent=2)); print(json.dumps(r["shap_mean_abs"], indent=2))
