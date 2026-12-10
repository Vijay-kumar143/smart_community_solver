"""Database seed script creating default admin, demo citizens, sample images, and complaints."""

import os
import sys
from datetime import datetime, timedelta, timezone
from PIL import Image, ImageDraw

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app  # noqa: E402
from database import db  # noqa: E402
from models.admin import Admin  # noqa: E402
from models.complaint import Category, Complaint, StatusHistory  # noqa: E402
from models.notification import Notification  # noqa: E402
from models.user import User  # noqa: E402
from scripts.init_db import ensure_mysql_database_exists, seed_categories  # noqa: E402


def _create_sample_image(upload_dir: str, filename: str, bg_color: tuple, label: str):
    """Generate a valid sample PNG image for seeded demo complaints."""
    os.makedirs(upload_dir, exist_ok=True)
    path = os.path.join(upload_dir, filename)
    if os.path.exists(path):
        return filename
    img = Image.new("RGB", (640, 400), color=bg_color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 620, 380], outline=(255, 255, 255), width=4)
    draw.text((48, 175), f"Sample Civic Evidence: {label}", fill=(255, 255, 255))
    img.save(path, format="PNG")
    return filename


def seed_all():
    """Populate database with admin account, sample users, and realistic complaints."""
    ensure_mysql_database_exists()
    app = create_app()

    with app.app_context():
        db.create_all()
        seed_categories()

        admin_username = os.environ.get("DEFAULT_ADMIN_USERNAME", "admin")
        admin_password = os.environ.get("DEFAULT_ADMIN_PASSWORD", "Admin@12345")

        if not Admin.query.filter_by(username=admin_username).first():
            admin = Admin(username=admin_username)
            admin.set_password(admin_password)
            db.session.add(admin)

        demo_users = [
            ("Priya Sharma", "priya@example.com", "+91 9876543210", "Citizen@123"),
            ("Rahul Verma", "rahul@example.com", "+91 9123456780", "Citizen@123"),
        ]
        user_map = {}
        for full_name, email, phone, pwd in demo_users:
            user = User.query.filter_by(email=email).first()
            if not user:
                user = User(full_name=full_name, email=email, phone=phone)
                user.set_password(pwd)
                db.session.add(user)
                db.session.flush()
            user_map[email] = user

        upload_dir = app.config["UPLOAD_FOLDER"]
        sample_images = {
            "Road Pothole": _create_sample_image(upload_dir, "sample_pothole.png", (51, 65, 85), "Road Pothole"),
            "Garbage": _create_sample_image(upload_dir, "sample_garbage.png", (120, 53, 15), "Garbage Accumulation"),
            "Water Leakage": _create_sample_image(upload_dir, "sample_water.png", (3, 105, 161), "Water Pipeline Leak"),
            "Drainage": _create_sample_image(upload_dir, "sample_drainage.png", (21, 94, 117), "Drainage Overflow"),
            "Streetlight": _create_sample_image(upload_dir, "sample_streetlight.png", (30, 41, 59), "Streetlight Outage"),
        }

        if Complaint.query.count() == 0:
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            categories = {c.category_name: c for c in Category.query.all()}

            samples = [
                {
                    "complaint_id": "CMP-20261201-POT001",
                    "user": user_map["priya@example.com"],
                    "category": "Road Pothole",
                    "title": "Deep pothole near Central Market intersection",
                    "description": "There is a big hole on the road right before the traffic signal causing two-wheelers to swerve dangerously.",
                    "location": "Central Market Main Road, Sector 4",
                    "latitude": 28.6139,
                    "longitude": 77.2090,
                    "predicted_category": "Road Pothole",
                    "predicted_priority": "High",
                    "assigned_priority": "High",
                    "status": "In Progress",
                    "admin_remarks": "Road maintenance crew dispatched for asphalt patching.",
                    "days_ago": 5,
                },
                {
                    "complaint_id": "CMP-20261203-GAR002",
                    "user": user_map["rahul@example.com"],
                    "category": "Garbage",
                    "title": "Overflowing garbage bins beside Green Park gate",
                    "description": "Garbage is accumulating near our house and the community bins have not been cleared for three days.",
                    "location": "Green Park Gate 2, Block B",
                    "latitude": 28.6225,
                    "longitude": 77.2165,
                    "predicted_category": "Garbage",
                    "predicted_priority": "Medium",
                    "assigned_priority": None,
                    "status": "Pending",
                    "admin_remarks": None,
                    "days_ago": 3,
                },
                {
                    "complaint_id": "CMP-20261204-WAT003",
                    "user": user_map["priya@example.com"],
                    "category": "Water Leakage",
                    "title": "Water gushing from ruptured municipal pipeline",
                    "description": "Water is leaking from the pipeline near the corner valve since morning, wasting clean drinking water.",
                    "location": "Nehru Avenue Junction, Ward 7",
                    "latitude": 28.6092,
                    "longitude": 77.2015,
                    "predicted_category": "Water Leakage",
                    "predicted_priority": "High",
                    "assigned_priority": "High",
                    "status": "Resolved",
                    "admin_remarks": "Damaged valve gasket replaced and water pressure restored.",
                    "days_ago": 4,
                },
                {
                    "complaint_id": "CMP-20261206-DRN004",
                    "user": user_map["rahul@example.com"],
                    "category": "Drainage",
                    "title": "Stormwater drainage overflowing onto footpath",
                    "description": "Drainage water is overflowing due to plastic blockage inside the roadside culvert.",
                    "location": "Station Road, Near Bus Depot",
                    "latitude": 28.6188,
                    "longitude": 77.2241,
                    "predicted_category": "Drainage",
                    "predicted_priority": "High",
                    "assigned_priority": None,
                    "status": "Pending",
                    "admin_remarks": None,
                    "days_ago": 2,
                },
                {
                    "complaint_id": "CMP-20261208-STR005",
                    "user": user_map["priya@example.com"],
                    "category": "Streetlight",
                    "title": "Three streetlights not working near school lane",
                    "description": "Street light is not working along the pedestrian lane outside the elementary school, leaving the stretch completely dark.",
                    "location": "Vidya Marg, Sector 9",
                    "latitude": 28.6270,
                    "longitude": 77.2048,
                    "predicted_category": "Streetlight",
                    "predicted_priority": "High",
                    "assigned_priority": "High",
                    "status": "Pending",
                    "admin_remarks": None,
                    "days_ago": 1,
                },
            ]

            for item in samples:
                created_time = now - timedelta(days=item["days_ago"])
                comp = Complaint(
                    complaint_id=item["complaint_id"],
                    user_id=item["user"].id,
                    category_id=categories[item["category"]].id,
                    title=item["title"],
                    description=item["description"],
                    image_filename=sample_images[item["category"]],
                    location=item["location"],
                    latitude=item["latitude"],
                    longitude=item["longitude"],
                    incident_datetime=created_time - timedelta(hours=2),
                    predicted_category=item["predicted_category"],
                    predicted_priority=item["predicted_priority"],
                    assigned_priority=item["assigned_priority"],
                    status=item["status"],
                    admin_remarks=item["admin_remarks"],
                    created_at=created_time,
                    updated_at=created_time + timedelta(hours=6),
                )
                db.session.add(comp)
                db.session.flush()

                db.session.add(
                    StatusHistory(
                        complaint_id=comp.id,
                        previous_status=None,
                        new_status="Pending",
                        admin_remarks="Complaint submitted by citizen.",
                        changed_at=created_time,
                    )
                )
                if item["status"] != "Pending":
                    db.session.add(
                        StatusHistory(
                            complaint_id=comp.id,
                            previous_status="Pending",
                            new_status=item["status"],
                            admin_remarks=item["admin_remarks"],
                            changed_at=created_time + timedelta(hours=6),
                        )
                    )
                db.session.add(
                    Notification(
                        user_id=item["user"].id,
                        complaint_id=comp.id,
                        message=f"Complaint {comp.complaint_id} is currently '{comp.status}'.",
                        is_read=False,
                        created_at=created_time + timedelta(hours=6),
                    )
                )

        db.session.commit()
        print("Database seeded successfully.")
        print(f"Admin username: {admin_username}")
        print("Demo citizen accounts: priya@example.com / rahul@example.com (password: Citizen@123)")


if __name__ == "__main__":
    seed_all()

