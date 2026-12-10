"""Flask route blueprints package."""

from routes.auth import auth_bp
from routes.user import user_bp
from routes.complaints import complaints_bp
from routes.admin import admin_bp

__all__ = ["auth_bp", "user_bp", "complaints_bp", "admin_bp"]

