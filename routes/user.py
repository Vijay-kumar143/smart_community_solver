"""User dashboard, profile management, and notification routes."""

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from database import db
from models.complaint import Complaint
from models.notification import Notification
from models.user import User
from routes.utils import get_current_user, is_valid_email, is_valid_phone, user_login_required

user_bp = Blueprint("user", __name__)


@user_bp.route("/dashboard")
@user_login_required
def dashboard():
    """User dashboard showing personal complaint metrics, recent complaints, and notifications."""
    current_user = get_current_user()
    base_query = Complaint.query.filter_by(user_id=current_user.id)

    total_complaints = base_query.count()
    pending_complaints = base_query.filter_by(status="Pending").count()
    in_progress_complaints = base_query.filter_by(status="In Progress").count()
    resolved_complaints = base_query.filter_by(status="Resolved").count()
    rejected_complaints = base_query.filter_by(status="Rejected").count()

    recent_complaints = (
        base_query.order_by(Complaint.created_at.desc()).limit(5).all()
    )

    notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(8)
        .all()
    )
    unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()

    return render_template(
        "user_dashboard.html",
        user=current_user,
        stats={
            "total": total_complaints,
            "pending": pending_complaints,
            "in_progress": in_progress_complaints,
            "resolved": resolved_complaints,
            "rejected": rejected_complaints,
        },
        recent_complaints=recent_complaints,
        notifications=notifications,
        unread_count=unread_count,
    )


@user_bp.route("/profile", methods=["GET", "POST"])
@user_login_required
def profile():
    """Allow logged-in users to edit their profile and optionally change their password."""
    current_user = get_current_user()

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip()
        current_password = request.form.get("current_password") or ""
        new_password = request.form.get("new_password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors = []
        if len(full_name) < 2 or len(full_name) > 120:
            errors.append("Full name must be between 2 and 120 characters.")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        if not is_valid_phone(phone):
            errors.append("Please enter a valid phone number.")

        existing_email = User.query.filter(User.email == email, User.id != current_user.id).first()
        if existing_email:
            errors.append("That email address is already registered to another account.")

        if new_password or confirm_password or current_password:
            if not current_user.check_password(current_password):
                errors.append("Current password is incorrect.")
            if len(new_password) < 8:
                errors.append("New password must be at least 8 characters long.")
            if new_password != confirm_password:
                errors.append("New password and confirmation do not match.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("profile.html", user=current_user), 400

        current_user.full_name = full_name
        current_user.email = email
        current_user.phone = phone
        if new_password:
            current_user.set_password(new_password)

        db.session.commit()
        session["user_name"] = current_user.full_name
        flash("Your profile has been updated.", "success")
        return redirect(url_for("user.profile"))

    return render_template("profile.html", user=current_user)


@user_bp.route("/notifications/<int:notif_id>/read", methods=["POST"])
@user_login_required
def mark_notification_read(notif_id: int):
    """Mark a single user notification as read."""
    current_user = get_current_user()
    notif = Notification.query.filter_by(id=notif_id, user_id=current_user.id).first_or_404()
    notif.is_read = True
    db.session.commit()
    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"status": "ok", "id": notif.id})
    return redirect(url_for("user.dashboard"))


@user_bp.route("/notifications/read-all", methods=["POST"])
@user_login_required
def mark_all_notifications_read():
    """Mark all notifications for the current user as read."""
    current_user = get_current_user()
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.", "info")
    return redirect(url_for("user.dashboard"))

