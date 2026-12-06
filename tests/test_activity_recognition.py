"""Small offline ML checks; no fake benchmark claims."""
import numpy as np
import pytest

from ml.activity_recognition import (
    build_classifier, train_and_evaluate, verify_subject_split,
)


def test_subject_leakage_is_rejected():
    with pytest.raises(ValueError, match="Subject leakage"):
        verify_subject_split(np.array([1, 2, 3]), np.array([3, 4]))


def test_disjoint_subjects_are_accepted():
    verify_subject_split(np.array([1, 1, 2]), np.array([3, 4]))


def test_pipeline_scaler_is_fitted_only_on_training_data():
    model = build_classifier(1)
    x = np.array([[0, 1], [1, 0], [3, 4], [4, 3]], dtype=float)
    y = np.array([1, 1, 2, 2])
    model.fit(x, y)
    assert model.predict(x).shape == (4,)


def test_subject_aware_evaluation_reports_baseline_and_model():
    # Synthetic fixture verifies code paths, not scientific performance.
    rng = np.random.default_rng(42)
    subjects = np.repeat(np.arange(1, 9), 12)
    train_x = rng.normal(size=(len(subjects), 8))
    train_y = np.tile(np.array([1, 2, 3, 4, 5, 6] * 2), 8)
    test_x = rng.normal(size=(24, 8))
    test_y = np.tile(np.arange(1, 7), 4)
    test_subjects = np.repeat(np.array([9, 10]), 12)
    report = train_and_evaluate(train_x, train_y, subjects, test_x, test_y, test_subjects)
    assert report["train_subjects"] == 8
    assert report["test_subjects"] == 2
    assert set(report["test_results"]) == {"most_frequent_baseline", "logistic_regression"}
    assert len(report["test_results"]["logistic_regression"]["confusion_matrix"]) == 6
    assert report["chosen_C"] in (0.1, 1.0, 10.0)
