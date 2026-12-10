"""AI-assisted complaint priority predictor.

Combines a trained Scikit-learn TF-IDF + LogisticRegression priority classifier
with transparent safety-keyword and category severity heuristics.
"""

import os
import joblib
from config import Config
from ai.train_model import train_and_save

HIGH_URGENCY_KEYWORDS = {
    "accident",
    "ambulance",
    "burst",
    "collapse",
    "collapsed",
    "dangerous",
    "electrocution",
    "emergency",
    "exposed wire",
    "exposed wires",
    "flood",
    "flooding",
    "gushing",
    "hazard",
    "hospital",
    "injury",
    "live wire",
    "open manhole",
    "overflowing",
    "ruptured",
    "school",
    "severe",
    "sewage",
    "sinkhole",
    "sparking",
    "urgent",
}

LOW_URGENCY_KEYWORDS = {
    "faded",
    "minor",
    "peeling",
    "slight",
    "small",
    "cosmetic",
}

PRIORITY_ORDER = {"Low": 1, "Medium": 2, "High": 3}


class PriorityPredictor:
    """Predicts complaint priority (High, Medium, Low) as an admin assistance tool."""

    def __init__(self, model_path: str = Config.PRIORITY_MODEL_PATH):
        self.model_path = model_path
        self._model = None

    def _ensure_loaded(self):
        if self._model is None:
            if not os.path.exists(self.model_path):
                train_and_save()
            self._model = joblib.load(self.model_path)

    def predict(self, text: str, category: str = "") -> dict:
        """Predict priority using trained ML model + explicit safety-keyword rules."""
        cleaned = (text or "").strip()
        combined_text = f"{category} {cleaned}".strip()
        lowered = combined_text.lower()

        if not cleaned:
            return {
                "priority": "Medium",
                "ml_priority": "Medium",
                "ml_confidence": 0.0,
                "method": "Default fallback (no description provided)",
                "reasons": ["No description text provided; defaulted to Medium."],
                "disclaimer": "AI-assisted estimate only. Administrators make the final priority decision.",
            }

        self._ensure_loaded()
        model_input = f"{category} | {cleaned}" if category else cleaned
        probabilities = self._model.predict_proba([model_input])[0]
        classes = list(self._model.classes_)
        ranked = sorted(zip(classes, probabilities), key=lambda item: item[1], reverse=True)
        ml_priority, ml_conf = str(ranked[0][0]), round(float(ranked[0][1]), 4)

        final_priority = ml_priority
        reasons = [
            f"Trained TF-IDF + LogisticRegression text model predicted {ml_priority} ({ml_conf:.0%} confidence)."
        ]

        matched_high = [kw for kw in sorted(HIGH_URGENCY_KEYWORDS) if kw in lowered]
        matched_low = [kw for kw in sorted(LOW_URGENCY_KEYWORDS) if kw in lowered]

        if matched_high and final_priority != "High":
            final_priority = "High"
            reasons.append(
                f"Elevated to High due to safety/urgency keywords: {', '.join(matched_high[:4])}."
            )
        elif matched_high:
            reasons.append(
                f"Reinforced by safety/urgency keywords: {', '.join(matched_high[:4])}."
            )
        elif matched_low and PRIORITY_ORDER[final_priority] > PRIORITY_ORDER["Low"] and not matched_high:
            if ml_conf < 0.65:
                final_priority = "Low"
                reasons.append(
                    f"Adjusted to Low due to minor-severity indicators ({', '.join(matched_low[:3])}) and moderate ML confidence."
                )

        if category in {"Water Leakage", "Drainage", "Streetlight"} and final_priority == "Low" and not matched_low:
            final_priority = "Medium"
            reasons.append(f"Category '{category}' carries baseline public utility impact (minimum Medium).")

        return {
            "priority": final_priority,
            "ml_priority": ml_priority,
            "ml_confidence": ml_conf,
            "method": "Hybrid (Scikit-learn TF-IDF + LogisticRegression + safety keyword rules)",
            "reasons": reasons,
            "disclaimer": "AI-assisted estimate only. Administrators make the final priority decision.",
        }
