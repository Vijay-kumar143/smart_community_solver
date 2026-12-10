"""Complaint reporting, listing, details, and AI REST API endpoints."""

from datetime import datetime
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import or_
from ai.classifier import ComplaintClassifier
from ai.duplicate_detector import DuplicateDetector
from ai.priority_predictor import PriorityPredictor
from database import db
from models.complaint import Category, Complaint, StatusHistory, generate_complaint_code
from models.notification import Notification
from routes.utils import (
    get_current_admin,
    get_current_user,
    parse_coordinates,
    user_login_required,
    validate_and_save_image,
)

complaints_bp = Blueprint("complaints", __name__)

classifier = ComplaintClassifier()
priority_predictor = PriorityPredictor()
duplicate_detector = DuplicateDetector()


def _parse_incident_datetime(raw_value: str | None) -> datetime:
    """Parse HTML datetime-local input or ISO string."""
    cleaned = (raw_value or "").strip()
    if not cleaned:
        raise ValueError("Please provide the date and time of the issue.")
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError("Invalid date and time format.") from exc


def _create_complaint_record(user, form_data, file_storage) -> tuple[Complaint, list[dict]]:
    """Shared validated complaint creation helper for web form and REST API."""
    title = (form_data.get("title") or "").strip()
    description = (form_data.get("description") or "").strip()
    category_id_raw = form_data.get("category_id")
    location = (form_data.get("location") or "").strip()
    lat_raw = form_data.get("latitude")
    lng_raw = form_data.get("longitude")
    incident_dt_raw = form_data.get("incident_datetime")

    if len(title) < 5 or len(title) > 200:
        raise ValueError("Complaint title must be between 5 and 200 characters.")
    if len(description) < 10:
        raise ValueError("Complaint description must be at least 10 characters long.")
    if len(location) < 3 or len(location) > 255:
        raise ValueError("Location must be between 3 and 255 characters.")

    try:
        category_id = int(category_id_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("Please select a valid problem category.") from exc

    category = db.session.get(Category, category_id)
    if not category:
        raise ValueError("Selected category does not exist.")

    latitude, longitude = parse_coordinates(
        str(lat_raw) if lat_raw is not None else None,
        str(lng_raw) if lng_raw is not None else None,
    )
    incident_dt = _parse_incident_datetime(incident_dt_raw)

    image_filename = validate_and_save_image(file_storage)

    combined_text = f"{title}. {description}"
    cat_prediction = classifier.predict(combined_text)
    pri_prediction = priority_predictor.predict(combined_text, category.category_name)

    # Check for possible duplicate complaints in the same area (non-blocking)
    active_candidates = [
        {
            "id": c.id,
            "complaint_id": c.complaint_id,
            "title": c.title,
            "description": c.description,
            "location": c.location,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "status": c.status,
            "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else "",
        }
        for c in Complaint.query.filter(Complaint.status != "Rejected").all()
    ]
    duplicates = duplicate_detector.find_similar(
        title=title,
        description=description,
        location=location,
        latitude=latitude,
        longitude=longitude,
        candidates=active_candidates,
    )

    complaint = Complaint(
        complaint_id=generate_complaint_code(),
        user_id=user.id,
        category_id=category.id,
        title=title,
        description=description,
        image_filename=image_filename,
        location=location,
        latitude=latitude,
        longitude=longitude,
        incident_datetime=incident_dt,
        predicted_category=cat_prediction["category"],
        predicted_priority=pri_prediction["priority"],
        status="Pending",
    )
    db.session.add(complaint)
    db.session.flush()

    history = StatusHistory(
        complaint_id=complaint.id,
        previous_status=None,
        new_status="Pending",
        admin_remarks="Complaint submitted and queued for review.",
    )
    notification = Notification(
        user_id=user.id,
        complaint_id=complaint.id,
        message=f"Your complaint {complaint.complaint_id} ('{complaint.title}') has been submitted with status Pending.",
    )
    db.session.add(history)
    db.session.add(notification)
    db.session.commit()

    return complaint, duplicates


@complaints_bp.route("/report-complaint", methods=["GET", "POST"])
@user_login_required
def report_complaint():
    """Complaint submission form with AI prediction, duplicate check, and Leaflet map."""
    current_user = get_current_user()
    categories = Category.query.order_by(Category.id.asc()).all()

    if request.method == "POST":
        try:
            complaint, duplicates = _create_complaint_record(
                user=current_user,
                form_data=request.form,
                file_storage=request.files.get("image"),
            )
        except ValueError as err:
            flash(str(err), "danger")
            return render_template(
                "report_complaint.html",
                categories=categories,
                form_data=request.form,
            ), 400

        if duplicates:
            dup_codes = ", ".join(d["complaint_id"] for d in duplicates)
            flash(
                f"Complaint {complaint.complaint_id} submitted successfully! Note: similar reports already exist in this area ({dup_codes}).",
                "warning",
            )
        else:
            flash(
                f"Complaint {complaint.complaint_id} submitted successfully! AI suggested priority: {complaint.predicted_priority}.",
                "success",
            )
        return redirect(url_for("complaints.complaint_details", complaint_code=complaint.complaint_id))

    return render_template("report_complaint.html", categories=categories, form_data={})


@complaints_bp.route("/my-complaints")
@user_login_required
def my_complaints():
    """List and filter complaints submitted by the currently logged-in user."""
    current_user = get_current_user()
    q = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "").strip()
    category_filter = (request.args.get("category_id") or "").strip()

    query = Complaint.query.filter_by(user_id=current_user.id)

    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                Complaint.complaint_id.ilike(like_term),
                Complaint.title.ilike(like_term),
                Complaint.description.ilike(like_term),
                Complaint.location.ilike(like_term),
            )
        )
    if status_filter:
        query = query.filter(Complaint.status == status_filter)
    if category_filter.isdigit():
        query = query.filter(Complaint.category_id == int(category_filter))

    complaints = query.order_by(Complaint.created_at.desc()).all()
    categories = Category.query.order_by(Category.id.asc()).all()

    return render_template(
        "my_complaints.html",
        complaints=complaints,
        categories=categories,
        filters={"q": q, "status": status_filter, "category_id": category_filter},
    )


@complaints_bp.route("/complaints/<string:complaint_code>")
def complaint_details(complaint_code: str):
    """View detailed status, image, map pin, and audit timeline of a complaint."""
    current_user = get_current_user()
    current_admin = get_current_admin()

    if not current_user and not current_admin:
        flash("Please log in to view complaint details.", "warning")
        return redirect(url_for("auth.login", next=request.path))

    complaint = Complaint.query.filter_by(complaint_id=complaint_code).first_or_404()

    # Enforce strict account isolation: regular users may only view their own complaints
    if not current_admin and complaint.user_id != current_user.id:
        abort(403)

    return render_template(
        "complaint_details.html",
        complaint=complaint,
        is_admin=bool(current_admin),
    )


# ----------------- REST API Endpoints -----------------


@complaints_bp.route("/api/ai/predict", methods=["POST"])
@user_login_required
def api_ai_predict():
    """Return live AI category and priority predictions from complaint text."""
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    description = (payload.get("description") or "").strip()
    category_name = (payload.get("category_name") or "").strip()

    combined = f"{title}. {description}".strip(" .")
    if len(combined) < 5:
        return jsonify({"error": "Enter at least 5 characters for AI prediction."}), 400

    cat_result = classifier.predict(combined)
    effective_category = category_name or cat_result["category"]
    pri_result = priority_predictor.predict(combined, effective_category)

    matched_cat = Category.query.filter_by(category_name=cat_result["category"]).first()

    return jsonify(
        {
            "predicted_category": cat_result["category"],
            "predicted_category_id": matched_cat.id if matched_cat else None,
            "category_confidence": cat_result["confidence"],
            "top_predictions": cat_result["top_predictions"],
            "predicted_priority": pri_result["priority"],
            "priority_details": pri_result,
        }
    )


@complaints_bp.route("/api/ai/check-duplicate", methods=["POST"])
@user_login_required
def api_check_duplicate():
    """Check whether similar complaints already exist in the same area."""
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    description = (payload.get("description") or "").strip()
    location = (payload.get("location") or "").strip()

    try:
        latitude, longitude = parse_coordinates(
            str(payload.get("latitude")) if payload.get("latitude") not in (None, "") else None,
            str(payload.get("longitude")) if payload.get("longitude") not in (None, "") else None,
        )
    except ValueError:
        latitude, longitude = None, None

    if len(f"{title} {description}".strip()) < 8 or (not location and latitude is None):
        return jsonify({"duplicates": []})

    candidates = [
        {
            "id": c.id,
            "complaint_id": c.complaint_id,
            "title": c.title,
            "description": c.description,
            "location": c.location,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "status": c.status,
            "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else "",
        }
        for c in Complaint.query.filter(Complaint.status != "Rejected").all()
    ]

    matches = duplicate_detector.find_similar(
        title=title,
        description=description,
        location=location,
        latitude=latitude,
        longitude=longitude,
        candidates=candidates,
    )
    return jsonify({"duplicates": matches})


@complaints_bp.route("/api/complaints/my", methods=["GET"])
@user_login_required
def api_my_complaints():
    """Return JSON list of complaints owned by the logged-in user."""
    current_user = get_current_user()
    complaints = (
        Complaint.query.filter_by(user_id=current_user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )
    return jsonify({"complaints": [c.to_dict() for c in complaints]})


@complaints_bp.route("/api/complaints", methods=["POST"])
@user_login_required
def api_create_complaint():
    """REST endpoint to submit a complaint via multipart/form-data."""
    current_user = get_current_user()
    try:
        complaint, duplicates = _create_complaint_record(
            user=current_user,
            form_data=request.form,
            file_storage=request.files.get("image"),
        )
    except ValueError as err:
        return jsonify({"error": str(err)}), 400

    return (
        jsonify(
            {
                "message": "Complaint submitted successfully.",
                "complaint": complaint.to_dict(),
                "possible_duplicates": duplicates,
            }
        ),
        201,
    )
