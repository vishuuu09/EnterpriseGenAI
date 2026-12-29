"""Document classification using a TF-IDF and Logistic Regression pipeline.

The built-in examples are demonstration data, not a production-labelled
training dataset. Replace them with reviewed labels before reporting
real-world model performance.
"""

from functools import lru_cache

import pandas as pd
from sqlalchemy import func, select
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.models import Classification


LABELS = ["finance", "technical", "legal", "marketing", "general"]
MODEL_VERSION = "tfidf-logreg-demo-v2"


def generate_demonstration_data() -> tuple[list[str], list[str]]:
    """Return the small, explicitly synthetic demonstration dataset."""
    texts = [
        "Revenue increased by 15% this quarter due to new product launch.",
        "Expense report shows total spending of $50K this month.",
        "Profit margin improved to 22% year-over-year.",
        "Losses decreased significantly in the last fiscal year.",
        "Tax implications of the new revenue recognition policy.",
        "Neural network model achieved highest accuracy on test set.",
        "Algorithm optimization improved processing speed by 30%.",
        "Network architecture designed for distributed computing.",
        "API integration enables external system communication.",
        "Code review completed for the new feature branch.",
        "Contract agreement signed between both parties.",
        "Compliance check passed for the new regulation.",
        "Litigation risk assessed for the proposed action.",
        "Regulatory requirements must be met for approval.",
        "Legal review completed the liability assessment.",
        "Promotional campaign launched across multiple channels.",
        "Brand awareness increased through social media efforts.",
        "Advertising budget allocated for quarterly goals.",
        "SEO optimization improved search rankings significantly.",
        "Analytics report shows conversion rate improvement.",
        "General documentation for internal reference.",
        "Miscellaneous notes from the meeting.",
        "Other category items not fitting above.",
        "Unknown classification pending further review.",
        "General purpose text for classification testing.",
    ]

    labels = (
        ["finance"] * 5
        + ["technical"] * 5
        + ["legal"] * 5
        + ["marketing"] * 5
        + ["general"] * 5
    )
    return texts, labels


@lru_cache(maxsize=1)
def _train_demo_model():
    """Train and cache the demonstration model."""
    texts, labels = generate_demonstration_data()

    X_train, X_test, y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=0.2,
        random_state=42,
        stratify=labels,
    )

    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(max_features=5000, ngram_range=(1, 2))),
            ("classifier", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )
    pipeline.fit(X_train, y_train)

    predictions = pipeline.predict(X_test)
    report = classification_report(
        y_test,
        predictions,
        labels=LABELS,
        output_dict=True,
        zero_division=0,
    )
    matrix = confusion_matrix(y_test, predictions, labels=LABELS)

    return pipeline, X_test, y_test, report, matrix


def train_classifier(db=None) -> tuple:
    """Return the cached demonstration model and its holdout evaluation.

    The db parameter remains for compatibility with existing callers.
    No database records are used as training labels.
    """
    pipeline, X_test, y_test, report, matrix = _train_demo_model()

    return (
        pipeline,
        X_test,
        y_test,
        float(report["accuracy"]),
        matrix,
    )


def evaluate_classification(db=None) -> dict:
    """Evaluate the demonstration model on its synthetic holdout dataset."""
    pipeline, X_test, y_test, report, matrix = _train_demo_model()

    return {
        "dataset_size": len(generate_demonstration_data()[0]),
        "dataset_type": "synthetic_demonstration",
        "train_test_split": "80/20",
        "class_distribution": dict(
            pd.Series(generate_demonstration_data()[1]).value_counts()
        ),
        "accuracy": float(report["accuracy"]),
        "precision": float(report["weighted avg"]["precision"]),
        "recall": float(report["weighted avg"]["recall"]),
        "f1_score": float(report["weighted avg"]["f1-score"]),
        "confusion_matrix": matrix.tolist(),
        "labels": LABELS,
        "model_version": MODEL_VERSION,
    }


def predict_classification(features=None, model=None) -> tuple[str, float]:
    """Predict a category from actual text or a dictionary containing text."""
    if isinstance(features, dict):
        features = (
            features.get("text")
            or features.get("content")
            or features.get("document_text")
        )

    if not isinstance(features, str) or not features.strip():
        raise ValueError(
            "Classification requires non-empty document text. "
            "Provide text, content, or document_text."
        )

    if model is None:
        model = _train_demo_model()[0]

    probabilities = model.predict_proba([features])[0]
    predicted_index = int(probabilities.argmax())

    # Use the model's actual class ordering, not a hardcoded index mapping.
    predicted_label = str(model.classes_[predicted_index])
    confidence = float(probabilities[predicted_index])

    return predicted_label, confidence


def get_class_distribution(db) -> dict[str, int]:
    """Get the count of saved classifications by predicted category."""
    statement = (
        select(
            Classification.predicted_class,
            func.count(Classification.id),
        )
        .group_by(Classification.predicted_class)
    )

    rows = db.execute(statement).all()
    return {label: count for label, count in rows}
