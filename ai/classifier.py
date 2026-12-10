"""AI complaint category classifier using trained TF-IDF + LogisticRegression."""

import json
import os
import joblib
from config import Config
from ai.train_model import train_and_save


class ComplaintClassifier:
    """Predicts the complaint category from title and description text."""

    def __init__(self, model_path: str = Config.CATEGORY_MODEL_PATH):
        self.model_path = model_path
        self._model = None

    def _ensure_loaded(self):
        if self._model is None:
            if not os.path.exists(self.model_path):
                train_and_save()
            self._model = joblib.load(self.model_path)

    def predict(self, text: str) -> dict:
        """Return predicted category, confidence, and top 3 candidate categories."""
        cleaned = (text or "").strip()
        if not cleaned:
            return {
                "category": "Other",
                "confidence": 0.0,
                "top_predictions": [],
            }

        self._ensure_loaded()
        probabilities = self._model.predict_proba([cleaned])[0]
        classes = list(self._model.classes_)

        ranked = sorted(
            zip(classes, probabilities),
            key=lambda item: item[1],
            reverse=True,
        )
        top_category, top_prob = ranked[0]

        return {
            "category": str(top_category),
            "confidence": round(float(top_prob), 4),
            "top_predictions": [
                {"category": str(cat), "confidence": round(float(prob), 4)}
                for cat, prob in ranked[:3]
            ],
        }

    @staticmethod
    def get_model_metrics() -> dict:
        """Load saved evaluation metrics JSON if available."""
        if not os.path.exists(Config.METRICS_PATH):
            train_and_save()
        with open(Config.METRICS_PATH, "r", encoding="utf-8") as handle:
            return json.load(handle)

