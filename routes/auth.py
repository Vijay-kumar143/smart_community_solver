"""Authentication and public landing routes for users and administrators."""

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from sqlalchemy import func
from database import db
from models.admin import Admin
from models.complaint import Category, Complaint
from models.user import User
from routes.utils import get_current_admin, get_current_user, is_valid_email, is_valid_phone

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    """Public home page displaying anonymized live community statistics."""
    total_complaints = Complaint.query.count()
    resolved_complaints = Complaint.query.filter_by(status="Resolved").count()
    active_complaints = Complaint.query.filter(Complaint.status.in_(["Pending", "In Progress"])).count()
    total_users = User.query.count()

    category_rows = (
        db.session.query(Category.category_name, Category.description, func.count(Complaint.id))
        .outerjoin(Complaint, Category.id == Complaint.category_id)
        .group_by(Category.id)
        .order_by(Category.id.asc())
        .all()
    )

    return render_template(
        "index.html",
        stats={
            "total_complaints": total_complaints,
            "resolved_complaints": resolved_complaints,
            "active_complaints": active_complaints,
            "total_users": total_users,
        },
        categories=category_rows,
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Community user registration page."""
    if get_current_user():
        return redirect(url_for("user.dashboard"))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors = []
        if len(full_name) < 2 or len(full_name) > 120:
            errors.append("Full name must be between 2 and 120 characters.")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        if not is_valid_phone(phone):
            errors.append("Please enter a valid phone number (7–20 digits/symbols).")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Password and Confirm Password do not match.")

        if not errors and User.query.filter_by(email=email).first():
            errors.append("An account with this email address already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "register.html",
                form_data={"full_name": full_name, "email": email, "phone": phone},
            ), 400

        user = User(full_name=full_name, email=email, phone=phone)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash("Registration successful! Please log in with your email and password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html", form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Community user login page."""
    if get_current_user():
        return redirect(url_for("user.dashboard"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template("login.html", email=email), 400

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Invalid email address or password.", "danger")
            return render_template("login.html", email=email), 401

        session.clear()
        session["user_id"] = user.id
        session["user_name"] = user.full_name
        session["role"] = "user"
        flash(f"Welcome back, {user.full_name}!", "success")

        next_url = request.args.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("/admin"):
            return redirect(next_url)
        return redirect(url_for("user.dashboard"))

    return render_template("login.html", email="")


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Log out the currently signed-in community user."""
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("auth.index"))


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """Separate secure administrator login page."""
    if get_current_admin():
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username or not password:
            flash("Please enter both admin username and password.", "danger")
            return render_template("admin_login.html", username=username), 400

        admin = Admin.query.filter_by(username=username).first()
        if not admin or not admin.check_password(password):
            flash("Invalid administrator credentials.", "danger")
            return render_template("admin_login.html", username=username), 401

        session.clear()
        session["admin_id"] = admin.id
        session["admin_username"] = admin.username
        session["role"] = "admin"
        flash("Signed in to Administrator Portal.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin_login.html", username="")


@auth_bp.route("/admin/logout", methods=["GET", "POST"])
def admin_logout():
    """Log out the currently signed-in administrator."""
    session.clear()
    flash("Administrator session ended.", "info")
    return redirect(url_for("auth.admin_login"))

