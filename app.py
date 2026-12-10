"""Main Flask application factory and entry point for Smart Community Problem Solver."""

import os
from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from config import Config
from database import db
from models.notification import Notification
from routes import admin_bp, auth_bp, complaints_bp, user_bp
from routes.utils import get_current_admin, get_current_user

csrf = CSRFProtect()


def create_app(config_class=Config) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["AI_MODELS_DIR"], exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    with app.app_context():
        db.create_all()

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(complaints_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_auth_context():
        current_user = get_current_user()
        current_admin = get_current_admin()
        unread_notifications = 0
        if current_user:
            unread_notifications = Notification.query.filter_by(
                user_id=current_user.id, is_read=False
            ).count()
        return {
            "current_user": current_user,
            "current_admin": current_admin,
            "unread_notifications_count": unread_notifications,
        }

    @app.errorhandler(403)
    def forbidden_error(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Access forbidden."}), 403
        return render_template("error.html", code=403, title="Access Forbidden", message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def not_found_error(_error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found."}), 404
        return render_template("error.html", code=404, title="Page Not Found", message="The requested page or complaint record could not be found."), 404

    @app.errorhandler(413)
    def payload_too_large(_error):
        max_mb = app.config.get("MAX_CONTENT_LENGTH_MB", 5)
        msg = f"Uploaded file exceeds the maximum allowed size of {max_mb} MB."
        if request.path.startswith("/api/"):
            return jsonify({"error": msg}), 413
        return render_template("error.html", code=413, title="File Too Large", message=msg), 413

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": f"CSRF validation failed: {error.description}"}), 400
        return render_template("error.html", code=400, title="Security Token Expired", message="Your form session expired. Please go back, refresh the page, and try again."), 400

    return app


app = create_app()

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)

