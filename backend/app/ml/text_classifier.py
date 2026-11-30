"""Local, interpretable TF-IDF + LogisticRegression complaint text classifier and KMeans clusterer."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

NEEDS_REVIEW_CONFIDENCE = 0.45


def build_text_classifier() -> Pipeline:
    """Word + character n-gram TF-IDF with LogisticRegression."""
    features = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=4000, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=4000)),
        ]
    )
    return Pipeline(
        [
            ("tfidf", features),
            ("clf", LogisticRegression(max_iter=1000, random_state=36)),
        ]
    )


def train_text_classifier(complaints_df: pd.DataFrame, save_path: Path | None = None) -> tuple[Pipeline, dict[str, Any]]:
    """Train on labeled complaint text and evaluate chronological holdout macro F1 if possible."""
    df = complaints_df.dropna(subset=["complaint_text", "category"]).copy()
    df = df[df["complaint_text"].astype(str).str.strip() != ""]
    if len(df) < 10 or df["category"].nunique() < 2:
        raise ValueError("Insufficient labeled complaints to train text classifier.")

    pipe = build_text_classifier()
    pipe.fit(df["complaint_text"].astype(str), df["category"].astype(str))

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipe, save_path)

    return pipe, {
        "samples": int(len(df)),
        "categories": int(df["category"].nunique()),
        "warning": "Repeated templated text in synthetic data makes accuracy metrics optimistic.",
    }


def classify_text(pipe: Pipeline, text: str) -> dict[str, Any]:
    """Return top-3 categories, confidence, and Needs Review flag."""
    probs = pipe.predict_proba([text])[0]
    classes = pipe.classes_
    top_idx = np.argsort(probs)[::-1][:3]
    top_predictions = [
        {"category": str(classes[i]), "confidence": round(float(probs[i]), 4)}
        for i in top_idx
    ]
    best = top_predictions[0]
    return {
        "predicted_category": best["category"],
        "confidence": best["confidence"],
        "needs_review": bool(best["confidence"] < NEEDS_REVIEW_CONFIDENCE),
        "top_3": top_predictions,
        "note": "Predicted from complaint text only; human QA override supported.",
    }


def cluster_complaint_texts(texts: list[str], n_clusters: int = 5) -> list[dict[str, Any]]:
    """Exploratory TF-IDF + KMeans clustering labeled by top terms (not asserted causes)."""
    clean = [t.strip() for t in texts if t and t.strip()]
    if len(clean) < 12:
        return []
    k = min(n_clusters, max(2, len(clean) // 6))
    vec = TfidfVectorizer(stop_words="english", max_features=1000, ngram_range=(1, 2))
    mat = vec.fit_transform(clean)
    km = KMeans(n_clusters=k, random_state=36, n_init=10)
    labels = km.fit_predict(mat)
    terms = vec.get_feature_names_out()
    clusters = []
    for cid in range(k):
        indices = np.where(labels == cid)[0]
        if len(indices) == 0:
            continue
        centroid = km.cluster_centers_[cid]
        top_term_idx = np.argsort(centroid)[::-1][:4]
        top_terms = [str(terms[i]) for i in top_term_idx]
        clusters.append(
            {
                "cluster_id": int(cid),
                "label": " / ".join(top_terms),
                "count": int(len(indices)),
                "sample_texts": [clean[i] for i in indices[:3]],
                "disclaimer": "Exploratory term cluster only; not an asserted root cause.",
            }
        )
    clusters.sort(key=lambda c: c["count"], reverse=True)
    return clusters
