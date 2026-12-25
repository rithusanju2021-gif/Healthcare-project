"""Future-Ready ML Classification Service (honest scaffold — ZERO fabricated accuracy).

Per engineering rules:
- Do NOT deploy an unvalidated model or invent accuracy metrics.
- Provides clean preprocessing, feature-matrix construction, Stratified K-Fold
  training/calibration hooks, and model-version metadata ready for when a
  clinically validated, de-identified labeled dataset is supplied.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class MLServiceStatus:
    status: str = "awaiting_validated_dataset"
    model_version: str | None = None
    is_active_for_inference: bool = False
    feature_schema: list[str] | None = None
    evaluation_metrics: dict[str, float] | None = None
    notice: str = (
        "No clinically validated labeled patient dataset is currently loaded. "
        "Live symptom ranking uses the transparent Entropy-Weighted Naive Bayes "
        "and rule-based safety engines instead of an unvalidated ML classifier."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "model_version": self.model_version,
            "is_active_for_inference": self.is_active_for_inference,
            "feature_schema_size": len(self.feature_schema or []),
            "evaluation_metrics": self.evaluation_metrics,
            "notice": self.notice,
        }


class OptionalMLClassifierService:
    """Reproducible training/evaluation scaffold using scikit-learn when data arrives."""

    def __init__(self, symptom_ids: list[str]) -> None:
        self.symptom_ids = list(symptom_ids)
        self._model = None
        self._status = MLServiceStatus(feature_schema=self.symptom_ids)

    def status(self) -> dict[str, Any]:
        return self._status.to_dict()

    def build_feature_vector(self, present: list[str], negated: list[str], duration_days: int | None = None) -> np.ndarray:
        """Encode present (+1), unknown (0), negated (-1) symptoms + capped duration."""
        p_set, n_set = set(present), set(negated)
        vec = [1.0 if s in p_set else (-1.0 if s in n_set else 0.0) for s in self.symptom_ids]
        vec.append(min(30.0, float(duration_days or 0)) / 30.0)
        return np.asarray(vec, dtype=np.float32)

    def train_and_evaluate(self, X: np.ndarray, y: np.ndarray, version: str = "v1") -> dict[str, Any]:
        """Train LogisticRegression + CalibratedClassifierCV with train/test split & Stratified K-Fold."""
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import accuracy_score, f1_score
        from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

        if len(X) < 30 or len(set(y)) < 2:
            raise ValueError("Validated dataset requires at least 30 samples and 2 classes before training.")

        X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
        base = LogisticRegression(max_iter=1000)
        clf = CalibratedClassifierCV(base, cv=min(3, min(list(np.bincount(y_tr)))))
        clf.fit(X_tr, y_tr)
        preds = clf.predict(X_te)

        cv_scores = cross_val_score(base, X, y, cv=StratifiedKFold(n_splits=min(5, min(list(np.bincount(y))))))
        metrics = {
            "test_accuracy": round(float(accuracy_score(y_te, preds)), 4),
            "test_macro_f1": round(float(f1_score(y_te, preds, average="macro")), 4),
            "cv_mean_accuracy": round(float(np.mean(cv_scores)), 4),
        }
        self._model = clf
        self._status = MLServiceStatus(
            status="trained_requires_clinical_review",
            model_version=version,
            is_active_for_inference=False,
            feature_schema=self.symptom_ids,
            evaluation_metrics=metrics,
            notice="Model trained on supplied dataset; requires independent clinical review before activation.",
        )
        return self._status.to_dict()
