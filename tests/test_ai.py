"""Unit tests for AI category classification, priority prediction, and duplicate detection."""

from ai.classifier import ComplaintClassifier
from ai.duplicate_detector import DuplicateDetector
from ai.priority_predictor import PriorityPredictor


def test_category_classifier_prompt_examples():
    clf = ComplaintClassifier()
    examples = [
        ("There is a big hole on the road", "Road Pothole"),
        ("Garbage is accumulating near our house", "Garbage"),
        ("Water is leaking from the pipeline", "Water Leakage"),
        ("Street light is not working", "Streetlight"),
        ("Drainage water is overflowing", "Drainage"),
    ]
    for text, expected in examples:
        result = clf.predict(text)
        assert result["category"] == expected
        assert result["confidence"] > 0.25


def test_priority_predictor_safety_escalation():
    predictor = PriorityPredictor()
    res = predictor.predict(
        "Exposed live wire sparking on broken streetlight pole outside school",
        category="Streetlight",
    )
    assert res["priority"] == "High"
    assert "Administrators make the final priority decision" in res["disclaimer"]


def test_duplicate_detector_same_area_only():
    detector = DuplicateDetector(similarity_threshold=0.35, max_distance_km=0.75)
    candidates = [
        {
            "id": 1,
            "complaint_id": "CMP-1001",
            "title": "Big pothole on Market Road",
            "description": "Deep hole on the road near Market Road signal.",
            "location": "Market Road Signal",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "status": "Pending",
            "created_at": "2026-12-09 10:00",
        },
        {
            "id": 2,
            "complaint_id": "CMP-1002",
            "title": "Big pothole on Market Road",
            "description": "Deep hole on the road near Market Road signal.",
            "location": "Far Away Highway",
            "latitude": 28.9000,
            "longitude": 77.5000,
            "status": "Pending",
            "created_at": "2026-12-09 10:00",
        },
    ]
    matches = detector.find_similar(
        title="Deep pothole on Market Road",
        description="Big hole on the road near Market Road signal.",
        location="Market Road",
        latitude=28.6142,
        longitude=77.2092,
        candidates=candidates,
    )
    assert len(matches) == 1
    assert matches[0]["complaint_id"] == "CMP-1001"

