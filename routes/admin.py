"""Administrator dashboard, complaint management, user directory, and analytics routes."""

import os
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func, or_
from ai.classifier import ComplaintClassifier
from database import db
from models.complaint import (
    VALID_PRIORITIES,
    VALID_STATUSES,
    Category,
    Complaint,
    StatusHistory,
)
from models.notification import Notification
from models.user import User
from routes.utils import admin_login_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _filtered_complaints_query():
    """Build filtered SQLAlchemy query from request args."""
    q = (request.args.get("q") or "").strip()
    category_id = (request.args.get("category_id") or "").strip()
    priority = (request.args.get("priority") or "").strip()
    status = (request.args.get("status") or "").strip()

    query = Complaint.query.join(User, Complaint.user_id == User.id).join(
        Category, Complaint.category_id == Category.id
    )

    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                Complaint.complaint_id.ilike(like_term),
                Complaint.title.ilike(like_term),
                Complaint.description.ilike(like_term),
                Complaint.location.ilike(like_term),
                User.full_name.ilike(like_term),
                User.email.ilike(like_term),
            )
        )
    if category_id.isdigit():
        query = query.filter(Complaint.category_id == int(category_id))
    if status in VALID_STATUSES:
        query = query.filter(Complaint.status == status)
    if priority in VALID_PRIORITIES:
        query = query.filter(
            func.coalesce(Complaint.assigned_priority, Complaint.predicted_priority) == priority
        )

    return query, {"q": q, "category_id": category_id, "priority": priority, "status": status}


@admin_bp.route("/dashboard")
@admin_login_required
def dashboard():
    """Admin dashboard with real DB metrics and live complaint map."""
    total_users = User.query.count()
    total_complaints = Complaint.query.count()
    pending_count = Complaint.query.filter_by(status="Pending").count()
    in_progress_count = Complaint.query.filter_by(status="In Progress").count()
    resolved_count = Complaint.query.filter_by(status="Resolved").count()
    high_priority_count = Complaint.query.filter(
        func.coalesce(Complaint.assigned_priority, Complaint.predicted_priority) == "High"
    ).count()

    recent_complaints = Complaint.query.order_by(Complaint.created_at.desc()).limit(8).all()

    map_complaints = [
        {
            "complaint_id": c.complaint_id,
            "title": c.title,
            "category": c.category.category_name if c.category else "Other",
            "priority": c.effective_priority,
            "status": c.status,
            "location": c.location,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "detail_url": url_for("complaints.complaint_details", complaint_code=c.complaint_id),
        }
        for c in Complaint.query.filter(
            Complaint.latitude.isnot(None), Complaint.longitude.isnot(None)
        ).all()
    ]

    return render_template(
        "admin_dashboard.html",
        stats={
            "total_users": total_users,
            "total_complaints": total_complaints,
            "pending": pending_count,
            "in_progress": in_progress_count,
            "resolved": resolved_count,
            "high_priority": high_priority_count,
        },
        recent_complaints=recent_complaints,
        map_complaints=map_complaints,
    )


@admin_bp.route("/complaints")
@admin_login_required
def manage_complaints():
    """Searchable and filterable table of all community complaints."""
    query, filters = _filtered_complaints_query()
    complaints = query.order_by(Complaint.created_at.desc()).all()
    categories = Category.query.order_by(Category.id.asc()).all()

    return render_template(
        "manage_complaints.html",
        complaints=complaints,
        categories=categories,
        filters=filters,
        statuses=VALID_STATUSES,
        priorities=VALID_PRIORITIES,
    )


@admin_bp.route("/complaints/<string:complaint_code>/update", methods=["POST"])
@admin_login_required
def update_complaint(complaint_code: str):
    """Update complaint status, assigned priority, and admin remarks with audit logging."""
    complaint = Complaint.query.filter_by(complaint_id=complaint_code).first_or_404()

    new_status = (request.form.get("status") or "").strip()
    new_priority = (request.form.get("assigned_priority") or "").strip()
    admin_remarks = (request.form.get("admin_remarks") or "").strip()

    if new_status not in VALID_STATUSES:
        flash("Invalid complaint status selected.", "danger")
        return redirect(request.referrer or url_for("admin.manage_complaints")), 400

    if new_priority and new_priority not in VALID_PRIORITIES:
        flash("Invalid priority level selected.", "danger")
        return redirect(request.referrer or url_for("admin.manage_complaints")), 400

    previous_status = complaint.status
    complaint.status = new_status
    complaint.assigned_priority = new_priority or None
    complaint.admin_remarks = admin_remarks or None

    if new_status != previous_status or admin_remarks:
        history = StatusHistory(
            complaint_id=complaint.id,
            previous_status=previous_status,
            new_status=new_status,
            admin_remarks=admin_remarks or f"Priority set to {complaint.effective_priority}.",
        )
        db.session.add(history)

    remark_suffix = f" Remarks: {admin_remarks}" if admin_remarks else ""
    notif = Notification(
        user_id=complaint.user_id,
        complaint_id=complaint.id,
        message=(
            f"Update on {complaint.complaint_id}: status is now '{new_status}' "
            f"(Priority: {complaint.effective_priority}).{remark_suffix}"
        ),
    )
    db.session.add(notif)
    db.session.commit()

    flash(f"Complaint {complaint.complaint_id} updated successfully.", "success")
    return redirect(request.referrer or url_for("complaints.complaint_details", complaint_code=complaint.complaint_id))


@admin_bp.route("/complaints/<string:complaint_code>/delete", methods=["POST"])
@admin_login_required
def delete_complaint(complaint_code: str):
    """Delete an inappropriate, test, or spam complaint after confirmation."""
    complaint = Complaint.query.filter_by(complaint_id=complaint_code).first_or_404()
    image_filename = complaint.image_filename

    db.session.delete(complaint)
    db.session.commit()

    # Remove uploaded file if no other complaint references it
    if image_filename and not image_filename.startswith("sample_"):
        still_used = Complaint.query.filter_by(image_filename=image_filename).first()
        if not still_used:
            file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], image_filename)
            if os.path.isfile(file_path):
                try:
                    os.remove(file_path)
                except OSError:
                    pass

    flash(f"Complaint {complaint_code} has been permanently deleted.", "info")
    return redirect(url_for("admin.manage_complaints"))


@admin_bp.route("/users")
@admin_login_required
def view_users():
    """View registered community users and their complaint counts."""
    users_with_counts = (
        db.session.query(User, func.count(Complaint.id).label("complaint_count"))
        .outerjoin(Complaint, User.id == Complaint.user_id)
        .group_by(User.id)
        .order_by(User.created_at.desc())
        .all()
    )
    return render_template("admin_users.html", users_with_counts=users_with_counts)


@admin_bp.route("/analytics")
@admin_login_required
def analytics():
    """Analytics dashboard with real DB aggregations and AI model evaluation metrics."""
    category_counts = (
        db.session.query(Category.category_name, func.count(Complaint.id))
        .outerjoin(Complaint, Category.id == Complaint.category_id)
        .group_by(Category.id)
        .order_by(Category.id.asc())
        .all()
    )

    status_counts_raw = dict(
        db.session.query(Complaint.status, func.count(Complaint.id))
        .group_by(Complaint.status)
        .all()
    )
    status_counts = {s: status_counts_raw.get(s, 0) for s in VALID_STATUSES}

    priority_expr = func.coalesce(Complaint.assigned_priority, Complaint.predicted_priority)
    priority_counts_raw = dict(
        db.session.query(priority_expr, func.count(Complaint.id))
        .group_by(priority_expr)
        .all()
    )
    priority_counts = {p: priority_counts_raw.get(p, 0) for p in VALID_PRIORITIES}

    all_complaints = Complaint.query.order_by(Complaint.created_at.asc()).all()
    monthly_counts: dict[str, int] = {}
    resolved_hours: list[float] = []
    ai_match_count = 0

    for comp in all_complaints:
        month_key = comp.created_at.strftime("%Y-%m") if comp.created_at else "Unknown"
        monthly_counts[month_key] = monthly_counts.get(month_key, 0) + 1
        if comp.category and comp.predicted_category == comp.category.category_name:
            ai_match_count += 1
        if comp.status == "Resolved" and comp.created_at and comp.updated_at:
            delta_hours = max(0.0, (comp.updated_at - comp.created_at).total_seconds() / 3600.0)
            resolved_hours.append(delta_hours)

    total = len(all_complaints)
    resolved_total = status_counts["Resolved"]
    resolution_rate = round((resolved_total / total) * 100, 1) if total else 0.0
    avg_resolution_hours = round(sum(resolved_hours) / len(resolved_hours), 1) if resolved_hours else 0.0
    ai_agreement_rate = round((ai_match_count / total) * 100, 1) if total else 0.0

    model_metrics = ComplaintClassifier.get_model_metrics()

    return render_template(
        "analytics.html",
        chart_data={
            "categories": {
                "labels": [row[0] for row in category_counts],
                "values": [row[1] for row in category_counts],
            },
            "statuses": {
                "labels": list(status_counts.keys()),
                "values": list(status_counts.values()),
            },
            "priorities": {
                "labels": list(priority_counts.keys()),
                "values": list(priority_counts.values()),
            },
            "monthly": {
                "labels": list(monthly_counts.keys()),
                "values": list(monthly_counts.values()),
            },
        },
        kpis={
            "total": total,
            "resolved": resolved_total,
            "resolution_rate": resolution_rate,
            "avg_resolution_hours": avg_resolution_hours,
            "ai_agreement_rate": ai_agreement_rate,
        },
        model_metrics=model_metrics,
    )


@admin_bp.route("/api/complaints", methods=["GET"])
@admin_login_required
def api_admin_complaints():
    """JSON REST API for filtered complaints list."""
    query, _ = _filtered_complaints_query()
    complaints = query.order_by(Complaint.created_at.desc()).all()
    return jsonify({"complaints": [c.to_dict(include_user=True) for c in complaints]})

