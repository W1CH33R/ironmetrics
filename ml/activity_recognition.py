"""Reproducible, subject-disjoint UCI HAR activity recognition experiment.

The UCI HAR dataset has six everyday activity labels, not gym exercises.
No personal IronMetrics workouts are used or uploaded.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

LABELS = (
    "WALKING", "WALKING_UPSTAIRS", "WALKING_DOWNSTAIRS",
    "SITTING", "STANDING", "LAYING",
)
PREFIX = "UCI HAR Dataset/"


def verify_subject_split(train_subjects: np.ndarray, test_subjects: np.ndarray) -> None:
    """Reject the experiment if any subject appears in both sets."""
    overlap = set(np.asarray(train_subjects).ravel()) & set(np.asarray(test_subjects).ravel())
    if overlap:
        raise ValueError(f"Subject leakage detected: {len(overlap)} overlapping subject IDs")


def load_official_split(archive: str | Path):
    """Read only fixed, expected files from the original UCI ZIP archive."""
    def read(zf: ZipFile, filename: str, *, integers: bool = False):
        name = PREFIX + filename
        with zf.open(name) as f:
            return np.loadtxt(f, dtype=np.int64 if integers else np.float64)

    with ZipFile(archive) as zf:
        x_train = read(zf, "train/X_train.txt")
        x_test = read(zf, "test/X_test.txt")
        y_train = read(zf, "train/y_train.txt", integers=True)
        y_test = read(zf, "test/y_test.txt", integers=True)
        s_train = read(zf, "train/subject_train.txt", integers=True)
        s_test = read(zf, "test/subject_test.txt", integers=True)
    if x_train.ndim != 2 or x_test.ndim != 2 or x_train.shape[1] != 561 or x_test.shape[1] != 561:
        raise ValueError("Expected 561 precomputed features per observation")
    if len(x_train) != len(y_train) or len(x_train) != len(s_train):
        raise ValueError("Training arrays have different lengths")
    if len(x_test) != len(y_test) or len(x_test) != len(s_test):
        raise ValueError("Test arrays have different lengths")
    if not np.isfinite(x_train).all() or not np.isfinite(x_test).all():
        raise ValueError("Features contain invalid values")
    if not set(np.unique(np.r_[y_train, y_test])).issubset(set(range(1, 7))):
        raise ValueError("Unexpected activity labels")
    verify_subject_split(s_train, s_test)
    return x_train, y_train, s_train, x_test, y_test, s_test


def build_classifier(c: float = 1.0):
    """Scale features within a pipeline to avoid validation leakage."""
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(C=c, max_iter=1500, random_state=42),
    )


def train_and_evaluate(x_train, y_train, train_subjects, x_test, y_test, test_subjects):
    """Choose C using training subjects only; evaluate untouched test subjects once."""
    verify_subject_split(train_subjects, test_subjects)
    if len(set(train_subjects)) < 4:
        raise ValueError("Need at least four distinct training subjects")
    indices_train, indices_val = next(
        GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42).split(
            x_train, y_train, groups=train_subjects
        )
    )
    verify_subject_split(train_subjects[indices_train], train_subjects[indices_val])
    candidates = []
    for c in (0.1, 1.0, 10.0):
        model = build_classifier(c)
        model.fit(x_train[indices_train], y_train[indices_train])
        pred = model.predict(x_train[indices_val])
        candidates.append((float(f1_score(y_train[indices_val], pred, average="macro", zero_division=0)), c))
    best_f1, best_c = max(candidates, key=lambda x: (x[0], -x[1]))

    model = build_classifier(best_c)
    model.fit(x_train, y_train)
    baseline = DummyClassifier(strategy="most_frequent").fit(x_train, y_train)
    outputs = {}
    for name, predictor in (("most_frequent_baseline", baseline), ("logistic_regression", model)):
        predictions = predictor.predict(x_test)
        outputs[name] = {
            "accuracy": float(accuracy_score(y_test, predictions)),
            "macro_f1": float(f1_score(y_test, predictions, average="macro", zero_division=0)),
            "confusion_matrix": confusion_matrix(y_test, predictions, labels=list(range(1, 7))).tolist(),
        }
    return {
        "dataset": "UCI HAR Using Smartphones (2012)",
        "target": "six everyday activities, not exercises or strength progress",
        "train_samples": int(len(y_train)),
        "test_samples": int(len(y_test)),
        "train_subjects": int(len(np.unique(train_subjects))),
        "test_subjects": int(len(np.unique(test_subjects))),
        "validation_macro_f1": best_f1,
        "chosen_C": best_c,
        "labels": list(LABELS),
        "test_results": outputs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", required=True, type=Path, help="Local original UCI HAR Dataset ZIP")
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    args = parser.parse_args()
    result = train_and_evaluate(*load_official_split(args.zip))
    report = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
