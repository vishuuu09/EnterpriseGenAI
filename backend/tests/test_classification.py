import pytest

from app.ml.classification import (
    LABELS,
    MODEL_VERSION,
    _train_demo_model,
    evaluate_classification,
    generate_demonstration_data,
    predict_classification,
    train_classifier,
)


def test_demonstration_dataset_has_five_balanced_categories():
    texts, labels = generate_demonstration_data()

    assert len(texts) == 25
    assert len(labels) == 25

    for label in LABELS:
        assert labels.count(label) == 5


def test_training_returns_expected_values():
    model, X_test, y_test, accuracy, matrix = train_classifier()

    assert model is not None
    assert len(X_test) == 5
    assert len(y_test) == 5
    assert 0.0 <= accuracy <= 1.0
    assert matrix.shape == (5, 5)


@pytest.mark.parametrize(
    "sample",
    [
        "Revenue increased during the financial quarter.",
        "Python API architecture and database integration.",
        "Contract compliance and regulatory obligations.",
        "Marketing campaign and brand awareness.",
        "General internal documentation and meeting notes.",
    ],
)
def test_prediction_returns_valid_category_and_confidence(sample):
    model = _train_demo_model()[0]

    label, confidence = predict_classification(sample, model=model)

    assert label in LABELS
    assert 0.0 <= confidence <= 1.0


def test_prediction_accepts_text_dictionary():
    label, confidence = predict_classification(
        {"text": "Python software architecture and API development."}
    )

    assert label in LABELS
    assert 0.0 <= confidence <= 1.0


@pytest.mark.parametrize(
    "invalid_input",
    [
        None,
        "",
        "   ",
        123,
        {},
        {"text": ""},
    ],
)
def test_prediction_rejects_empty_or_invalid_input(invalid_input):
    with pytest.raises(ValueError):
        predict_classification(invalid_input)


def test_evaluation_reports_synthetic_dataset_metadata():
    result = evaluate_classification()

    assert result["dataset_size"] == 25
    assert result["dataset_type"] == "synthetic_demonstration"
    assert result["train_test_split"] == "80/20"
    assert result["model_version"] == MODEL_VERSION
    assert result["labels"] == LABELS

    for metric in ("accuracy", "precision", "recall", "f1_score"):
        assert 0.0 <= result[metric] <= 1.0

    assert len(result["confusion_matrix"]) == 5


def test_model_training_is_cached():
    first = _train_demo_model()
    second = _train_demo_model()

    assert first[0] is second[0]
