"""Database initialization script for Smart Community Problem Solver."""

import os
import sys
import pymysql

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app  # noqa: E402
from database import db  # noqa: E402
from models.complaint import Category  # noqa: E402

DEFAULT_CATEGORIES = [
    ("Road Pothole", "Damaged roads, potholes, cracked asphalt, and unsafe road surfaces."),
    ("Garbage", "Uncollected waste, overflowing bins, illegal dumping, and garbage accumulation."),
    ("Water Leakage", "Leaking water pipes, burst mains, wasted clean water, and supply line leaks."),
    ("Drainage", "Blocked drains, overflowing sewage, clogged stormwater grates, and waterlogging."),
    ("Streetlight", "Non-working, flickering, or damaged street lamps and dark public pathways."),
    ("Public Cleanliness", "Littering, unsanitary public spaces, dirty parks, and foul odors."),
    ("Other", "Other local community infrastructure, safety, or civic maintenance issues."),
]


def ensure_mysql_database_exists():
    """Create the MySQL database schema if it does not exist yet."""
    if os.environ.get("DATABASE_URL", "").startswith("sqlite"):
        return

    db_host = os.environ.get("DB_HOST", "localhost")
    db_port = int(os.environ.get("DB_PORT", "3306"))
    db_user = os.environ.get("DB_USER", "root")
    db_password = os.environ.get("DB_PASSWORD", "")
    db_name = os.environ.get("DB_NAME", "smart_community_db")

    conn = pymysql.connect(
        host=db_host,
        port=db_port,
        user=db_user,
        password=db_password,
        charset="utf8mb4",
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            )
        conn.commit()
    finally:
        conn.close()


def seed_categories():
    """Insert default supported problem categories idempotently."""
    inserted = 0
    for name, description in DEFAULT_CATEGORIES:
        if not Category.query.filter_by(category_name=name).first():
            db.session.add(Category(category_name=name, description=description))
            inserted += 1
    db.session.commit()
    return inserted


def init_database():
    """Create database, tables, and default categories."""
    ensure_mysql_database_exists()
    app = create_app()
    with app.app_context():
        db.create_all()
        inserted = seed_categories()
        print(f"Database tables initialized. Categories inserted: {inserted}.")


if __name__ == "__main__":
    init_database()

