"""Pre-dispatch risk and conditional category ML pipelines.
Strictly uses ONLY pre-dispatch features (no future/complaint leakage).
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CAT_FEATURES = ["product_id", "customer_id", "line_id", "supplier_id", "shift", "test_result"]
NUM_FEATURES = [
    "units_dispatched",
    "temp_deviation_z",
    "moisture_deviation_z",
    "weight_deviation_pct",
    "seal_defect_pct",
    "storage_days",
]
ALL_FEATURES = CAT_FEATURES + NUM_FEATURES
FEATURE_SCHEMA_VERSION = "v1.0-predispatch-12"

FORBIDDEN_LEAKAGE_FIELDS = {
    "batch_id",
    "external_batch_id",
    "complaint_date",
    "complaint_text",
    "category",
    "severity",
    "suspected_root_cause",
    "root_cause_verified",
    "corrective_action",
    "action_effectiveness",
    "closed_date",
    "complaint_within_30d",
    "observation_end",
    "dispatch_date",
}

HUMAN_FEATURE_LABELS = {
    "product_id": ("Product", ""),
    "customer_id": ("Customer", ""),
    "line_id": ("Production Line", ""),
    "supplier_id": ("Supplier", ""),
    "shift": ("Shift", ""),
    "test_result": ("Pre-Dispatch QA Test", ""),
    "units_dispatched": ("Units Dispatched", "units"),
    "temp_deviation_z": ("|Temperature Deviation|", "z-score"),
    "moisture_deviation_z": ("|Moisture Deviation|", "z-score"),
    "weight_deviation_pct": ("Weight Deviation", "%"),
    "seal_defect_pct": ("Seal Defect Rate", "%"),
    "storage_days": ("Pre-Dispatch Storage", "days"),
}


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Select ONLY the 12 pre-dispatch features and take abs() of signed z-deviations."""
    missing = [c for c in ALL_FEATURES if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required pre-dispatch features: {missing}")
    x = df[ALL_FEATURES].copy()
    x["temp_deviation_z"] = pd.to_numeric(x["temp_deviation_z"], errors="coerce").abs()
    x["moisture_deviation_z"] = pd.to_numeric(x["moisture_deviation_z"], errors="coerce").abs()
    for col in ["units_dispatched", "weight_deviation_pct", "seal_defect_pct", "storage_days"]:
        x[col] = pd.to_numeric(x[col], errors="coerce")
    for col in CAT_FEATURES:
        x[col] = x[col].astype(str)
    return x


def build_logistic_pipeline() -> Pipeline:
    """Build the scikit-learn preprocessing + LogisticRegression pipeline."""
    return Pipeline(
        [
            (
                "preprocess",
                ColumnTransformer(
                    [
                        (
                            "cat",
                            Pipeline(
                                [
                                    ("impute", SimpleImputer(strategy="most_frequent")),
                                    ("encode", OneHotEncoder(handle_unknown="ignore")),
                                ]
                            ),
                            CAT_FEATURES,
                        ),
                        (
                            "num",
                            Pipeline(
                                [
                                    ("impute", SimpleImputer(strategy="median")),
                                    ("scale", StandardScaler()),
                                ]
                            ),
                            NUM_FEATURES,
                        ),
                    ]
                ),
            ),
            ("clf", LogisticRegression(max_iter=1000, random_state=36)),
        ]
    )


def chronological_split(
    batches_df: pd.DataFrame,
    train_end: str = "2022-01-01",
    val_end: str = "2024-01-01",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int]:
    """Split mature batches chronologically without random shuffling.
    Purges immature or boundary-straddling records.
    """
    df = batches_df.copy()
    df = df[df["complaint_within_30d"].isin([0, 1])].copy()
    df["_dispatch"] = pd.to_datetime(df["dispatch_date"], errors="coerce")
    df["_obs_end"] = pd.to_datetime(df["observation_end"], errors="coerce")
    df = df.dropna(subset=["_dispatch", "_obs_end"])

    t_cut = pd.Timestamp(train_end)
    v_cut = pd.Timestamp(val_end)

    train = df[df["_obs_end"] < t_cut].copy()
    val = df[(df["_dispatch"] >= t_cut) & (df["_obs_end"] < v_cut)].copy()
    test = df[df["_dispatch"] >= v_cut].copy()

    purged = len(df) - (len(train) + len(val) + len(test))
    return train, val, test, int(purged)


def compute_dataset_hash(df: pd.DataFrame) -> str:
    cols = sorted([c for c in ALL_FEATURES + ["complaint_within_30d"] if c in df.columns])
    payload = df[cols].to_json(orient="records")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def train_and_evaluate(
    batches_df: pd.DataFrame,
    complaints_df: pd.DataFrame,
    models_dir: Path,
    workspace_id: int,
    train_end: str = "2022-01-01",
    val_end: str = "2024-01-01",
    algorithm: str = "logistic_regression",
) -> dict[str, Any]:
    """Train pre-dispatch risk model and conditional category model on chronological splits."""
    train, val, test, purged = chronological_split(batches_df, train_end, val_end)

    if len(train) < 20 or len(val) < 10 or len(test) < 10:
        raise ValueError(
            f"Insufficient matured data for chronological split (train={len(train)}, val={len(val)}, test={len(test)})."
        )
    if train["complaint_within_30d"].nunique() < 2:
        raise ValueError("Training split contains only a single class; cannot train binary classifier.")
    if val["complaint_within_30d"].nunique() < 2:
        raise ValueError("Validation split contains only a single class; cannot select threshold.")

    target = "complaint_within_30d"
    risk_model = build_logistic_pipeline()
    risk_model.fit(prepare_features(train), train[target].astype(int))

    val_probs = risk_model.predict_proba(prepare_features(val))[:, 1]
    thresholds = np.arange(0.10, 0.61, 0.01)
    threshold = float(
        max(thresholds, key=lambda t: f1_score(val[target].astype(int), val_probs >= t, zero_division=0))
    )

    test_y = test[target].astype(int)
    test_probs = risk_model.predict_proba(prepare_features(test))[:, 1]
    test_preds = test_probs >= threshold

    tn, fp, fn, tp = confusion_matrix(test_y, test_preds, labels=[0, 1]).ravel().tolist()

    metrics = {
        "split": {
            "train": int(len(train)),
            "validation": int(len(val)),
            "test": int(len(test)),
            "purged_boundary": int(purged),
            "train_end": f"outcome observed before {train_end}",
            "validation_end": f"outcome observed before {val_end}",
            "test_dispatch": f"{val_end[:4]}+",
        },
        "threshold_selected_on_validation": threshold,
        "test": {
            "roc_auc": float(roc_auc_score(test_y, test_probs)) if test_y.nunique() > 1 else None,
            "pr_auc_average_precision": float(average_precision_score(test_y, test_probs)) if test_y.nunique() > 1 else None,
            "positive_prevalence": float(test_y.mean()),
            "brier": float(brier_score_loss(test_y, test_probs)),
            "precision": float(precision_score(test_y, test_preds, zero_division=0)),
            "recall": float(recall_score(test_y, test_preds, zero_division=0)),
            "f1": float(f1_score(test_y, test_preds, zero_division=0)),
            "confusion_matrix_tn_fp_fn_tp": [int(tn), int(fp), int(fn), int(tp)],
        },
        "limitation": (
            "Synthetic or historical estimates; low precision requires QA review. "
            "Conditional category model is demonstrative and not independently evaluated."
        ),
    }

    # Train conditional category model on positive historical training batches
    cat_model = None
    if not complaints_df.empty and "batch_id" in complaints_df.columns:
        pos_train = train.merge(
            complaints_df[["batch_id", "category"]].drop_duplicates(subset=["batch_id"]),
            on="batch_id",
            how="inner",
        )
        if len(pos_train) >= 10 and pos_train["category"].nunique() >= 2:
            cat_model = build_logistic_pipeline()
            cat_model.fit(prepare_features(pos_train), pos_train["category"].astype(str))

    models_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    risk_path = models_dir / f"risk_model_ws{workspace_id}_{ts}.joblib"
    cat_path = models_dir / f"category_model_ws{workspace_id}_{ts}.joblib"

    joblib.dump(risk_model, risk_path)
    if cat_model is not None:
        joblib.dump(cat_model, cat_path)

    return {
        "algorithm": algorithm,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "data_hash": compute_dataset_hash(batches_df),
        "train_window": f"obs_end < {train_end}",
        "validation_window": f"{train_end} <= dispatch < obs_end < {val_end}",
        "test_window": f"dispatch >= {val_end}",
        "metrics_json": metrics,
        "threshold": threshold,
        "artifact_path": str(risk_path),
        "category_artifact_path": str(cat_path) if cat_model is not None else None,
    }


def _humanize_feature(raw_name: str, feature_values: dict[str, Any]) -> tuple[str, str]:
    """Convert sklearn transformed feature name into human-readable label and unit."""
    clean = raw_name.split("__", 1)[-1]
    for feat in CAT_FEATURES:
        prefix = f"{feat}_"
        if clean.startswith(prefix):
            val = clean[len(prefix) :]
            label, unit = HUMAN_FEATURE_LABELS.get(feat, (feat, ""))
            return f"{label}: {val}", unit
    label, unit = HUMAN_FEATURE_LABELS.get(clean, (clean, ""))
    val = feature_values.get(clean, "")
    return f"{label} ({val} {unit})".strip() if unit else f"{label} ({val})", unit


def score_single_record(
    risk_model: Pipeline,
    cat_model: Pipeline | None,
    features: dict[str, Any],
    threshold: float,
) -> dict[str, Any]:
    """Score a single pre-dispatch feature dictionary and compute signed log-odds contributions."""
    df = pd.DataFrame([features])
    x = prepare_features(df)
    prob = float(risk_model.predict_proba(x)[0, 1])
    above_threshold = bool(prob >= threshold)
    risk_band = "ELEVATED" if above_threshold else "BASELINE"

    # Compute signed log-odds contributions relative to fitted intercept
    prep_step = risk_model.named_steps["preprocess"]
    clf_step = risk_model.named_steps["clf"]
    z = prep_step.transform(x)
    if hasattr(z, "toarray"):
        z = z.toarray()
    names = prep_step.get_feature_names_out()
    raw_contribs = z[0] * clf_step.coef_[0]

    # Aggregate active contributions (non-zero transformed entries or numeric features)
    contrib_list = []
    for idx, name in enumerate(names):
        val = float(raw_contribs[idx])
        if abs(val) > 1e-6 or name.startswith("num__"):
            human_label, unit = _humanize_feature(str(name), features)
            contrib_list.append(
                {
                    "feature": str(name),
                    "label": human_label,
                    "unit": unit,
                    "contribution": round(val, 4),
                    "direction": "increases_risk" if val >= 0 else "decreases_risk",
                }
            )
    contrib_list.sort(key=lambda item: abs(item["contribution"]), reverse=True)

    conditional_categories = []
    if cat_model is not None:
        cat_probs = cat_model.predict_proba(x)[0]
        top_idx = np.argsort(cat_probs)[::-1][:3]
        for j in top_idx:
            p_cat = float(cat_probs[j])
            conditional_categories.append(
                {
                    "category": str(cat_model.classes_[j]),
                    "probability_given_complaint": round(p_cat, 4),
                    "joint_probability": round(prob * p_cat, 4),
                }
            )

    return {
        "probability": round(prob, 6),
        "threshold": round(threshold, 4),
        "above_threshold": above_threshold,
        "risk_band": risk_band,
        "conditional_categories": conditional_categories,
        "contributions": contrib_list[:8],
    }
