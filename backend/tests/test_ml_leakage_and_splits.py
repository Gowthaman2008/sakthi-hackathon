"""Tests for feature leakage prevention, chronological splitting, and data readiness checks."""
import pandas as pd
import pytest

from app.config import settings
from app.ml.pipeline import ALL_FEATURES, FORBIDDEN_LEAKAGE_FIELDS, chronological_split, prepare_features, train_and_evaluate


def test_prepare_features_excludes_leakage_columns():
    df = pd.DataFrame(
        [
            {
                "product_id": "P01",
                "customer_id": "C001",
                "line_id": "L01",
                "supplier_id": "S01",
                "shift": "A",
                "test_result": "PASS",
                "units_dispatched": 500,
                "temp_deviation_z": -1.8,
                "moisture_deviation_z": -0.5,
                "weight_deviation_pct": 0.8,
                "seal_defect_pct": 0.4,
                "storage_days": 5,
                # Leakage columns that must be dropped
                "complaint_within_30d": 1,
                "complaint_text": "Seal broken",
                "category": "Packaging",
                "observation_end": "2024-02-01",
            }
        ]
    )
    x = prepare_features(df)
    assert list(x.columns) == ALL_FEATURES
    assert set(x.columns).isdisjoint(FORBIDDEN_LEAKAGE_FIELDS)
    assert x["temp_deviation_z"].iloc[0] == 1.8
    assert x["moisture_deviation_z"].iloc[0] == 0.5


def test_chronological_split_purges_boundary_records():
    batches_df = pd.read_csv(settings.data_dir / "batches.csv")
    train, val, test, purged = chronological_split(batches_df, "2022-01-01", "2024-01-01")
    assert len(train) == 7450
    assert len(val) == 963
    assert len(test) == 1000
    assert purged == 87
    assert pd.to_datetime(train["observation_end"]).max() < pd.Timestamp("2022-01-01")
    assert pd.to_datetime(val["dispatch_date"]).min() >= pd.Timestamp("2022-01-01")
    assert pd.to_datetime(val["observation_end"]).max() < pd.Timestamp("2024-01-01")
    assert pd.to_datetime(test["dispatch_date"]).min() >= pd.Timestamp("2024-01-01")


def test_train_rejects_single_class_or_insufficient_data(tmp_path):
    df = pd.DataFrame(
        [
            {
                "batch_id": f"B-{i}",
                "dispatch_date": "2021-01-01",
                "observation_end": "2021-01-31",
                "complaint_within_30d": 0,
                "product_id": "P01",
                "customer_id": "C001",
                "line_id": "L01",
                "supplier_id": "S01",
                "shift": "A",
                "test_result": "PASS",
                "units_dispatched": 100,
                "temp_deviation_z": 0.1,
                "moisture_deviation_z": 0.1,
                "weight_deviation_pct": 0.2,
                "seal_defect_pct": 0.1,
                "storage_days": 3,
            }
            for i in range(25)
        ]
    )
    with pytest.raises(ValueError):
        train_and_evaluate(df, pd.DataFrame(), tmp_path, workspace_id=99)
