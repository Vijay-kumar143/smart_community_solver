"""Duplicate complaint detector using TF-IDF cosine similarity and area proximity."""

import math
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

GENERIC_LOCATION_WORDS = {
    "area",
    "avenue",
    "block",
    "city",
    "colony",
    "cross",
    "lane",
    "main",
    "near",
    "opposite",
    "road",
    "sector",
    "street",
    "ward",
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return 2 * radius_km * math.asin(min(1.0, math.sqrt(a)))


def tokenize_location(location: str) -> set[str]:
    """Extract meaningful location tokens for area matching."""
    tokens = set(re.findall(r"[a-z0-9]+", (location or "").lower()))
    return {tok for tok in tokens if len(tok) > 1 and tok not in GENERIC_LOCATION_WORDS}


class DuplicateDetector:
    """Detects potentially duplicate complaints in the same area via TF-IDF cosine similarity."""

    def __init__(self, similarity_threshold: float = 0.38, max_distance_km: float = 0.75):
        self.similarity_threshold = similarity_threshold
        self.max_distance_km = max_distance_km

    def find_similar(
        self,
        title: str,
        description: str,
        location: str,
        latitude: float | None,
        longitude: float | None,
        candidates: list[dict],
        top_n: int = 3,
    ) -> list[dict]:
        """Return existing complaints in the same area that closely match the text.

        Each candidate dict is expected to have:
        id, complaint_id, title, description, location, latitude, longitude, status, created_at
        """
        query_text = f"{title or ''} {description or ''}".strip()
        if not query_text or not candidates:
            return []

        area_filtered = []
        query_loc_tokens = tokenize_location(location)

        for cand in candidates:
            cand_lat = cand.get("latitude")
            cand_lon = cand.get("longitude")
            distance_km = None
            same_area = False
            area_reason = ""

            if (
                latitude is not None
                and longitude is not None
                and cand_lat is not None
                and cand_lon is not None
            ):
                distance_km = haversine_km(latitude, longitude, float(cand_lat), float(cand_lon))
                if distance_km <= self.max_distance_km:
                    same_area = True
                    area_reason = f"{distance_km:.2f} km away"

            if not same_area and query_loc_tokens:
                cand_loc_tokens = tokenize_location(cand.get("location", ""))
                shared = query_loc_tokens & cand_loc_tokens
                if shared:
                    same_area = True
                    area_reason = f"Matching area keywords: {', '.join(sorted(shared)[:3])}"

            if same_area:
                area_filtered.append((cand, distance_km, area_reason))

        if not area_filtered:
            return []

        corpus = [query_text] + [
            f"{item[0].get('title', '')} {item[0].get('description', '')}".strip()
            for item in area_filtered
        ]

        vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        try:
            tfidf_matrix = vectorizer.fit_transform(corpus)
        except ValueError:
            return []

        similarities = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:])[0]
        matches = []
        for idx, sim in enumerate(similarities):
            score = float(sim)
            if score >= self.similarity_threshold:
                cand, dist_km, area_reason = area_filtered[idx]
                matches.append(
                    {
                        "id": cand.get("id"),
                        "complaint_id": cand.get("complaint_id"),
                        "title": cand.get("title"),
                        "location": cand.get("location"),
                        "status": cand.get("status"),
                        "created_at": cand.get("created_at"),
                        "similarity": round(score, 4),
                        "distance_km": round(dist_km, 2) if dist_km is not None else None,
                        "area_reason": area_reason,
                    }
                )

        matches.sort(key=lambda item: item["similarity"], reverse=True)
        return matches[:top_n]

