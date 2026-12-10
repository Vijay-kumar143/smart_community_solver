"""Shared route helpers, decorators, input validation, and safe upload handling."""

import os
import re
import uuid
from functools import wraps
from flask import current_app, flash, jsonify, redirect, request, session, url_for
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename
from database import db
from models.admin import Admin
from models.user import User

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^[0-9+\-\s()]{7,20}$")


def _wants_json() -> bool:
    return "/api/" in request.path or request.is_json


def get_current_user() -> User | None:
    """Return the currently logged-in User object, or None."""
    user_id = session.get("user_id")
    if not user_id or session.get("role") != "user":
        return None
    return db.session.get(User, user_id)


def get_current_admin() -> Admin | None:
    """Return the currently logged-in Admin object, or None."""
    admin_id = session.get("admin_id")
    if not admin_id or session.get("role") != "admin":
        return None
    return db.session.get(Admin, admin_id)


def user_login_required(view_func):
    """Restrict access to authenticated community users."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user is None:
            if _wants_json():
                return jsonify({"error": "Authentication required. Please log in."}), 401
            flash("Please log in to access your account.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def admin_login_required(view_func):
    """Restrict access strictly to authenticated administrators."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        admin = get_current_admin()
        if admin is None:
            if _wants_json():
                return jsonify({"error": "Administrator authentication required."}), 403
            flash("Administrator access required. Please log in as admin.", "danger")
            return redirect(url_for("auth.admin_login"))
        return view_func(*args, **kwargs)

    return wrapped


def is_valid_email(email: str) -> bool:
    return bool(email and len(email) <= 150 and EMAIL_REGEX.match(email))


def is_valid_phone(phone: str) -> bool:
    return bool(phone and PHONE_REGEX.match(phone))


def parse_coordinates(lat_raw: str | None, lng_raw: str | None) -> tuple[float | None, float | None]:
    """Parse and validate optional latitude/longitude coordinates."""
    lat_str = (lat_raw or "").strip()
    lng_str = (lng_raw or "").strip()
    if not lat_str and not lng_str:
        return None, None
    if bool(lat_str) != bool(lng_str):
        raise ValueError("Both latitude and longitude must be provided together.")
    try:
        lat = float(lat_str)
        lng = float(lng_str)
    except ValueError as exc:
        raise ValueError("Coordinates must be valid numeric values.") from exc
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        raise ValueError("Latitude must be between -90 and 90, and longitude between -180 and 180.")
    return round(lat, 6), round(lng, 6)


def validate_and_save_image(file_storage, upload_folder: str | None = None) -> str:
    """Validate uploaded image extension, size, and real image bytes, then save securely."""
    if not file_storage or not file_storage.filename:
        raise ValueError("Please upload an image showing the problem (JPG, JPEG, or PNG).")

    original_name = secure_filename(file_storage.filename)
    if "." not in original_name:
        raise ValueError("Uploaded file must have a valid image extension (.jpg, .jpeg, .png).")

    ext = original_name.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_EXTENSIONS", {"jpg", "jpeg", "png"})
    if ext not in allowed:
        raise ValueError("Only JPG, JPEG, and PNG image files are allowed.")

    # Check actual stream size
    file_storage.stream.seek(0, os.SEEK_END)
    size_bytes = file_storage.stream.tell()
    file_storage.stream.seek(0)
    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)
    if size_bytes == 0:
        raise ValueError("Uploaded image file is empty.")
    if size_bytes > max_bytes:
        max_mb = max_bytes / (1024 * 1024)
        raise ValueError(f"Image size exceeds the {max_mb:.0f} MB limit.")

    # Verify real image contents using Pillow
    try:
        img = Image.open(file_storage.stream)
        img.verify()
        if img.format not in {"JPEG", "PNG"}:
            raise ValueError("Uploaded file content must be a valid JPEG or PNG image.")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Invalid or corrupted image file. Please upload a valid JPG or PNG image.") from exc
    finally:
        file_storage.stream.seek(0)

    target_dir = upload_folder or current_app.config["UPLOAD_FOLDER"]
    os.makedirs(target_dir, exist_ok=True)
    unique_filename = f"{uuid.uuid4().hex}_{original_name}"
    save_path = os.path.join(target_dir, unique_filename)
    file_storage.save(save_path)
    return unique_filename
