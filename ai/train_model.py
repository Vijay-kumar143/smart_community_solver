"""Training script for AI complaint category and priority classifiers."""

import csv
import json
import os
import sys
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

DATASET_PATH = os.path.join(BASE_DIR, "ai", "dataset.csv")
MODELS_DIR = os.path.join(BASE_DIR, "ai", "saved_models")
CATEGORY_MODEL_PATH = os.path.join(MODELS_DIR, "category_classifier.joblib")
PRIORITY_MODEL_PATH = os.path.join(MODELS_DIR, "priority_classifier.joblib")
METRICS_PATH = os.path.join(MODELS_DIR, "model_metrics.json")


def load_dataset(csv_path: str = DATASET_PATH):
    """Load complaint texts, categories, and priority labels from CSV."""
    texts, categories, priorities = [], [], []
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            text = (row.get("text") or "").strip()
            category = (row.get("category") or "").strip()
            priority = (row.get("priority") or "").strip()
            if text and category and priority:
                texts.append(text)
                categories.append(category)
                priorities.append(priority)
    return texts, categories, priorities


def build_pipeline(c_value: float = 3.0) -> Pipeline:
    """Create a word+char TF-IDF + LogisticRegression classification pipeline."""
    return Pipeline(
        [
            (
                "features",
                FeatureUnion(
                    [
                        (
                            "word",
                            TfidfVectorizer(
                                ngram_range=(1, 2),
                                min_df=1,
                                sublinear_tf=True,
                            ),
                        ),
                        (
                            "char",
                            TfidfVectorizer(
                                analyzer="char_wb",
                                ngram_range=(3, 5),
                                min_df=2,
                                sublinear_tf=True,
                            ),
                        ),
                    ]
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    alpha=1.0 / c_value,
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )


def evaluate_and_train(texts, labels, c_value: float):
    """Evaluate a model via stratified split + CV, then refit on all samples."""
    x_train, x_test, y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=0.20,
        random_state=42,
        stratify=labels,
    )

    eval_pipeline = build_pipeline(c_value=c_value)
    eval_pipeline.fit(x_train, y_train)
    y_pred = eval_pipeline.predict(x_test)

    holdout_accuracy = float(accuracy_score(y_test, y_pred))
    holdout_macro_f1 = float(f1_score(y_test, y_pred, average="macro"))
    report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(build_pipeline(c_value=c_value), texts, labels, cv=cv, scoring="accuracy")

    # Fit final deployable model on 100% of the training dataset after evaluation
    final_pipeline = build_pipeline(c_value=c_value)
    final_pipeline.fit(texts, labels)

    metrics = {
        "total_samples": len(texts),
        "train_samples": len(x_train),
        "test_samples": len(x_test),
        "holdout_accuracy": round(holdout_accuracy, 4),
        "holdout_macro_f1": round(holdout_macro_f1, 4),
        "cv_5fold_mean_accuracy": round(float(cv_scores.mean()), 4),
        "cv_5fold_std": round(float(cv_scores.std()), 4),
        "classes": sorted(list(set(labels))),
        "classification_report": report,
    }
    return final_pipeline, metrics


def train_and_save() -> dict:
    """Train both category and priority models and persist artifacts + metrics."""
    os.makedirs(MODELS_DIR, exist_ok=True)
    texts, categories, priorities = load_dataset()

    category_model, category_metrics = evaluate_and_train(texts, categories, c_value=4.0)
    priority_inputs = [f"{cat} | {txt}" for txt, cat in zip(texts, categories)]
    priority_model, priority_metrics = evaluate_and_train(priority_inputs, priorities, c_value=2.0)

    joblib.dump(category_model, CATEGORY_MODEL_PATH)
    joblib.dump(priority_model, PRIORITY_MODEL_PATH)

    summary = {
        "dataset_path": "ai/dataset.csv",
        "dataset_size": len(texts),
        "category_classifier": {
            "algorithm": "TF-IDF (1-2 ngrams) + LogisticRegression",
            **category_metrics,
        },
        "priority_classifier": {
            "algorithm": "TF-IDF (1-2 ngrams) + LogisticRegression (combined with safety keyword checks at inference)",
            **priority_metrics,
        },
        "limitations": [
            "Trained on a compact domain dataset of community reports; unseen slang or rare phrasing may reduce accuracy.",
            "TF-IDF represents bag-of-words n-grams and does not capture deep contextual semantics or sarcasm.",
            "Priority prediction is an assistance tool only; real-world severity depends on local context verified by administrators.",
        ],
    }

    with open(METRICS_PATH, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)

    return summary


if __name__ == "__main__":
    results = train_and_save()
    print("=== AI Model Training Complete ===")
    print(f"Dataset size: {results['dataset_size']} samples")
    cat = results["category_classifier"]
    print(
        f"Category Classifier -> Holdout Accuracy: {cat['holdout_accuracy']:.2%}, "
        f"Macro F1: {cat['holdout_macro_f1']:.2%}, "
        f"5-Fold CV Accuracy: {cat['cv_5fold_mean_accuracy']:.2%} (+/- {cat['cv_5fold_std']:.2%})"
    )
    pri = results["priority_classifier"]
    print(
        f"Priority Classifier -> Holdout Accuracy: {pri['holdout_accuracy']:.2%}, "
        f"Macro F1: {pri['holdout_macro_f1']:.2%}, "
        f"5-Fold CV Accuracy: {pri['cv_5fold_mean_accuracy']:.2%} (+/- {pri['cv_5fold_std']:.2%})"
    )
    print(f"Saved models to: {MODELS_DIR}")
