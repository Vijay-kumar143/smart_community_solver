"""Pytest fixtures for Smart Community Problem Solver."""

import io
import os
import re
import sys
import tempfile
import pytest
from PIL import Image

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app  # noqa: E402
from config import TestConfig  # noqa: E402
from database import db  # noqa: E402
from models.admin import Admin  # noqa: E402
from models.complaint import Category  # noqa: E402
from models.user import User  # noqa: E402
from scripts.init_db import DEFAULT_CATEGORIES  # noqa: E402


@pytest.fixture
def app():
    """Create a fresh Flask app and in-memory database for each test."""
    upload_dir = tempfile.mkdtemp(prefix="scs_uploads_")

    class IsolatedTestConfig(TestConfig):
        UPLOAD_FOLDER = upload_dir
        SECRET_KEY = "test-secret-key-for-pytest-only"

    flask_app = create_app(IsolatedTestConfig)
    with flask_app.app_context():
        db.create_all()
        for name, desc in DEFAULT_CATEGORIES:
            db.session.add(Category(category_name=name, description=desc))

        user1 = User(full_name="Alice Citizen", email="alice@example.com", phone="9876543210")
        user1.set_password("Password123")
        user2 = User(full_name="Bob Citizen", email="bob@example.com", phone="9123456789")
        user2.set_password("Password123")
        admin = Admin(username="testadmin")
        admin.set_password("AdminPass123")

        db.session.add_all([user1, user2, admin])
        db.session.commit()

    yield flask_app

    with flask_app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """Return Flask test client."""
    return app.test_client()


def extract_csrf(html_bytes: bytes) -> str:
    """Extract CSRF token from HTML response meta tag or hidden input."""
    text = html_bytes.decode("utf-8", errors="ignore")
    meta_match = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', text)
    if meta_match:
        return meta_match.group(1)
    input_match = re.search(r'name="csrf_token"\s+value="([^"]+)"', text)
    if input_match:
        return input_match.group(1)
    return ""


def make_test_image_bytes(fmt: str = "PNG") -> io.BytesIO:
    """Create valid in-memory image bytes for upload tests."""
    buf = io.BytesIO()
    img = Image.new("RGB", (120, 120), color=(20, 90, 140))
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf
