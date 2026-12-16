"""Fault classification model training, loading and inference.

A multi-class Random Forest is trained on the project's existing dataset
(``breakdown_type`` labels) so predictions come from a fitted model rather than
hardcoded outputs. The original binary risk model is reused for the breakdown
probability. All evaluation metrics are stored alongside the model and shown
in the app without exaggeration.
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split

from . import config
from .data_processing import load_dataset, reading_to_model_frame


def train_fault_model(dataset_path: str = config.DATASET_PATH) -> dict[str, Any]:
    """Train, evaluate and save the multi-class fault classifier."""
    frame = load_dataset(dataset_path)
    if "fault_label" not in frame.columns:
        raise ValueError("Dataset does not contain a breakdown_type/fault_label column.")

    x = frame[config.MODEL_FEATURES]
    y = frame["fault_label"]
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=42, stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=200,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)

    labels = sorted(y.unique().tolist())
    report = classification_report(
        y_test, predictions, labels=labels, output_dict=True, zero_division=0
    )
    metrics = {
        "accuracy": round(float(accuracy_score(y_test, predictions)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_test, predictions)), 4),
        "precision_weighted": round(float(precision_score(y_test, predictions, average="weighted", zero_division=0)), 4),
        "recall_weighted": round(float(recall_score(y_test, predictions, average="weighted", zero_division=0)), 4),
        "f1_weighted": round(float(f1_score(y_test, predictions, average="weighted", zero_division=0)), 4),
        "f1_macro": round(float(f1_score(y_test, predictions, average="macro", zero_division=0)), 4),
        "per_class": {
            label: {
                "precision": round(float(report[label]["precision"]), 4),
                "recall": round(float(report[label]["recall"]), 4),
                "f1": round(float(report[label]["f1-score"]), 4),
                "support": int(report[label]["support"]),
            }
            for label in labels
        },
        "confusion_matrix": confusion_matrix(y_test, predictions, labels=labels).tolist(),
    }

    os.makedirs(config.MODELS_DIR, exist_ok=True)
    joblib.dump(model, config.FAULT_MODEL_PATH)
    metadata = {
        "model_type": "RandomForestClassifier",
        "features": config.MODEL_FEATURES,
        "classes": labels,
        "training_rows": int(len(x_train)),
        "testing_rows": int(len(x_test)),
        "random_state": 42,
        "dataset": os.path.relpath(dataset_path, config.BASE_DIR),
        "metrics": metrics,
        "caveat": (
            "Trained on a synthetic academic dataset. Results demonstrate the "
            "workflow and must not be treated as a certified vehicle diagnosis."
        ),
    }
    with open(config.FAULT_METADATA_PATH, "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2, ensure_ascii=False)
    return metadata


def load_fault_model() -> tuple[Any | None, dict[str, Any] | None]:
    """Load the trained fault model and its metadata, if available."""
    if not os.path.exists(config.FAULT_MODEL_PATH):
        return None, None
    try:
        model = joblib.load(config.FAULT_MODEL_PATH)
    except Exception:
        return None, None
    metadata = None
    if os.path.exists(config.FAULT_METADATA_PATH):
        try:
            with open(config.FAULT_METADATA_PATH, encoding="utf-8") as handle:
                metadata = json.load(handle)
        except (OSError, json.JSONDecodeError):
            metadata = None
    return model, metadata


def load_binary_model() -> Any | None:
    """Load the original binary breakdown-risk model from the existing project."""
    if not os.path.exists(config.BINARY_MODEL_PATH):
        return None
    try:
        return joblib.load(config.BINARY_MODEL_PATH)
    except Exception:
        return None


def predict(
    reading: dict[str, Any], vehicle: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Run the trained models on one reading and return model-level results."""
    frame = reading_to_model_frame(reading, vehicle)
    fault_model, metadata = load_fault_model()
    binary_model = load_binary_model()

    result: dict[str, Any] = {
        "model_fault": None,
        "model_confidence": 0.0,
        "class_probabilities": {},
        "breakdown_probability": None,
        "fault_model_available": fault_model is not None,
        "binary_model_available": binary_model is not None,
        "metadata": metadata,
        "notes": [],
    }

    if fault_model is not None:
        try:
            probabilities = fault_model.predict_proba(frame)[0]
            classes = list(fault_model.classes_)
            class_probabilities = {
                str(label): float(probability)
                for label, probability in zip(classes, probabilities)
            }
            best_index = int(np.argmax(probabilities))
            result["model_fault"] = str(classes[best_index])
            result["model_confidence"] = round(float(probabilities[best_index]), 4)
            result["class_probabilities"] = class_probabilities
            if "No Fault Detected" in class_probabilities:
                result["breakdown_probability"] = round(
                    100.0 * (1.0 - class_probabilities["No Fault Detected"]), 2
                )
        except Exception as exc:
            result["notes"].append(f"Fault model inference failed: {exc}")

    if binary_model is not None:
        try:
            probability_index = list(binary_model.classes_).index(1)
            result["breakdown_probability"] = round(
                100.0 * float(binary_model.predict_proba(frame)[0][probability_index]), 2
            )
        except Exception as exc:
            result["notes"].append(f"Binary risk model inference failed: {exc}")

    if result["breakdown_probability"] is None:
        result["notes"].append("No model available; only rule-based results are shown.")
    return result


def feature_importance() -> list[tuple[str, float]]:
    """Return the fitted model's global feature importances."""
    model, _ = load_fault_model()
    if model is None or not hasattr(model, "feature_importances_"):
        return []
    pairs = zip(config.MODEL_FEATURES, model.feature_importances_)
    return sorted(((str(name), float(value)) for name, value in pairs),
                  key=lambda item: item[1], reverse=True)


def model_metrics() -> dict[str, Any] | None:
    """Return saved evaluation metrics for display in the UI."""
    _, metadata = load_fault_model()
    return metadata.get("metrics") if metadata else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train the fault classification model")
    parser.add_argument("--dataset", default=config.DATASET_PATH)
    args = parser.parse_args()
    info = train_fault_model(args.dataset)
    print("Fault model trained and saved.")
    print(f"Location: {config.FAULT_MODEL_PATH}")
    print(f"Accuracy: {info['metrics']['accuracy'] * 100:.2f}%")
    print(f"F1 (weighted): {info['metrics']['f1_weighted']:.4f}")
    print("Per-class metrics:")
    for label, values in info["metrics"]["per_class"].items():
        print(f"  {label}: precision={values['precision']:.2f}, "
              f"recall={values['recall']:.2f}, f1={values['f1']:.2f}")
