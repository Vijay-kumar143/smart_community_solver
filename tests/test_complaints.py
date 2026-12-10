"""Complaint submission, upload validation, user isolation, and admin management tests."""

import io
from models.complaint import Category, Complaint, StatusHistory
from models.notification import Notification
from tests.conftest import extract_csrf, make_test_image_bytes


def _login_user(client, email: str, password: str = "Password123"):
    page = client.get("/login")
    csrf = extract_csrf(page.data)
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": email, "password": password},
        follow_redirects=True,
    )


def _login_admin(client):
    page = client.get("/admin/login")
    csrf = extract_csrf(page.data)
    client.post(
        "/admin/login",
        data={"csrf_token": csrf, "username": "testadmin", "password": "AdminPass123"},
        follow_redirects=True,
    )


def test_complaint_submission_and_ai_fields(client, app):
    _login_user(client, "alice@example.com")

    report_page = client.get("/report-complaint")
    assert report_page.status_code == 200
    csrf = extract_csrf(report_page.data)

    with app.app_context():
        pothole_cat = Category.query.filter_by(category_name="Road Pothole").first()
        cat_id = pothole_cat.id

    resp = client.post(
        "/report-complaint",
        data={
            "csrf_token": csrf,
            "title": "Big pothole on Maple Road",
            "description": "There is a big hole on the road near the intersection causing accidents.",
            "category_id": str(cat_id),
            "location": "Maple Road Crossing, Sector 2",
            "latitude": "28.613900",
            "longitude": "77.209000",
            "incident_datetime": "2026-12-10T09:30",
            "image": (make_test_image_bytes("PNG"), "pothole.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"submitted successfully" in resp.data

    with app.app_context():
        comp = Complaint.query.first()
        assert comp is not None
        assert comp.complaint_id.startswith("CMP-")
        assert comp.predicted_category == "Road Pothole"
        assert comp.predicted_priority == "High"
        assert comp.status == "Pending"
        assert comp.image_filename.endswith("_pothole.png")
        assert StatusHistory.query.filter_by(complaint_id=comp.id).count() == 1
        assert Notification.query.filter_by(complaint_id=comp.id).count() == 1


def test_reject_invalid_image_upload(client, app):
    _login_user(client, "alice@example.com")
    report_page = client.get("/report-complaint")
    csrf = extract_csrf(report_page.data)

    with app.app_context():
        cat_id = Category.query.first().id

    # Fake PNG containing plain text bytes
    resp = client.post(
        "/report-complaint",
        data={
            "csrf_token": csrf,
            "title": "Invalid image upload attempt",
            "description": "Water is leaking from the pipeline on street 5.",
            "category_id": str(cat_id),
            "location": "Street 5",
            "incident_datetime": "2026-12-10T10:00",
            "image": (io.BytesIO(b"not-a-real-image"), "fake.png"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert b"Invalid or corrupted image file" in resp.data


def test_user_isolation_and_admin_workflow(client, app):
    # Alice submits a complaint
    _login_user(client, "alice@example.com")
    report_page = client.get("/report-complaint")
    csrf = extract_csrf(report_page.data)
    with app.app_context():
        cat_id = Category.query.filter_by(category_name="Garbage").first().id

    client.post(
        "/report-complaint",
        data={
            "csrf_token": csrf,
            "title": "Garbage accumulation near apartment",
            "description": "Garbage is accumulating near our house for four days.",
            "category_id": str(cat_id),
            "location": "Greenwood Avenue Block A",
            "latitude": "28.620000",
            "longitude": "77.210000",
            "incident_datetime": "2026-12-10T08:00",
            "image": (make_test_image_bytes("JPEG"), "trash.jpg"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    with app.app_context():
        comp_code = Complaint.query.first().complaint_id

    # Bob logs in with a separate browser session and tries to view Alice's complaint -> must be 403
    bob_client = app.test_client()
    _login_user(bob_client, "bob@example.com")
    bob_view = bob_client.get(f"/complaints/{comp_code}")
    assert bob_view.status_code == 403

    # Bob checks duplicate detection API in the same area -> gets non-blocking warning
    bob_dash = bob_client.get("/report-complaint")
    bob_csrf = extract_csrf(bob_dash.data)
    dup_resp = bob_client.post(
        "/api/ai/check-duplicate",
        json={
            "title": "Garbage accumulation near apartment",
            "description": "Garbage is accumulating near our house and smelling bad.",
            "location": "Greenwood Avenue Block A",
            "latitude": 28.6201,
            "longitude": 77.2101,
        },
        headers={"X-CSRFToken": bob_csrf},
    )
    assert dup_resp.status_code == 200
    assert len(dup_resp.get_json()["duplicates"]) >= 1

    # Admin logs in with an admin session, updates status & remarks, then deletes a spam test
    admin_client = app.test_client()
    _login_admin(admin_client)
    admin_dash = admin_client.get("/admin/dashboard")
    assert admin_dash.status_code == 200
    admin_csrf = extract_csrf(admin_dash.data)

    upd = admin_client.post(
        f"/admin/complaints/{comp_code}/update",
        data={
            "csrf_token": admin_csrf,
            "status": "In Progress",
            "assigned_priority": "High",
            "admin_remarks": "Sanitation truck assigned.",
        },
        follow_redirects=True,
    )
    assert upd.status_code == 200
    assert b"updated successfully" in upd.data

    with app.app_context():
        comp = Complaint.query.filter_by(complaint_id=comp_code).first()
        assert comp.status == "In Progress"
        assert comp.assigned_priority == "High"
        assert comp.admin_remarks == "Sanitation truck assigned."
        assert StatusHistory.query.filter_by(complaint_id=comp.id).count() == 2

    # Admin analytics renders cleanly
    analytics = admin_client.get("/admin/analytics")
    assert analytics.status_code == 200
    assert b"Category Classifier" in analytics.data

    # Admin deletes complaint
    del_resp = admin_client.post(
        f"/admin/complaints/{comp_code}/delete",
        data={"csrf_token": admin_csrf},
        follow_redirects=True,
    )
    assert del_resp.status_code == 200
    assert b"permanently deleted" in del_resp.data
    with app.app_context():
        assert Complaint.query.filter_by(complaint_id=comp_code).first() is None

