"""Authentication, authorization, and profile management tests."""

from models.user import User
from tests.conftest import extract_csrf


def test_user_registration_and_login(client, app):
    resp = client.get("/register")
    assert resp.status_code == 200
    csrf = extract_csrf(resp.data)

    # Password mismatch should fail cleanly
    bad_resp = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "full_name": "Charlie Test",
            "email": "charlie@example.com",
            "phone": "9988776655",
            "password": "StrongPassword1",
            "confirm_password": "MismatchPassword",
        },
    )
    assert bad_resp.status_code == 400
    assert b"do not match" in bad_resp.data

    # Valid registration
    ok_resp = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "full_name": "Charlie Test",
            "email": "charlie@example.com",
            "phone": "9988776655",
            "password": "StrongPassword1",
            "confirm_password": "StrongPassword1",
        },
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    assert b"Registration successful" in ok_resp.data

    with app.app_context():
        user = User.query.filter_by(email="charlie@example.com").first()
        assert user is not None
        assert user.password_hash != "StrongPassword1"
        assert user.check_password("StrongPassword1")

    # Login
    login_page = client.get("/login")
    login_csrf = extract_csrf(login_page.data)
    login_resp = client.post(
        "/login",
        data={
            "csrf_token": login_csrf,
            "email": "charlie@example.com",
            "password": "StrongPassword1",
        },
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    assert b"Citizen Dashboard" in login_resp.data


def test_role_based_access_control(client):
    # Regular user cannot access admin dashboard or admin API
    login_page = client.get("/login")
    csrf = extract_csrf(login_page.data)
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": "alice@example.com", "password": "Password123"},
        follow_redirects=True,
    )

    admin_page = client.get("/admin/dashboard")
    assert admin_page.status_code == 302
    assert "/admin/login" in admin_page.headers["Location"]

    admin_api = client.get("/admin/api/complaints")
    assert admin_api.status_code == 403


def test_admin_login_and_logout(client):
    page = client.get("/admin/login")
    assert page.status_code == 200
    csrf = extract_csrf(page.data)

    resp = client.post(
        "/admin/login",
        data={"csrf_token": csrf, "username": "testadmin", "password": "AdminPass123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Administrator Dashboard" in resp.data

    logout_csrf = extract_csrf(resp.data)
    out = client.post("/admin/logout", data={"csrf_token": logout_csrf}, follow_redirects=True)
    assert out.status_code == 200
    assert b"Administrator session ended" in out.data


def test_profile_update(client, app):
    page = client.get("/login")
    csrf = extract_csrf(page.data)
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": "alice@example.com", "password": "Password123"},
        follow_redirects=True,
    )

    prof = client.get("/profile")
    prof_csrf = extract_csrf(prof.data)
    updated = client.post(
        "/profile",
        data={
            "csrf_token": prof_csrf,
            "full_name": "Alice Updated",
            "email": "alice@example.com",
            "phone": "9000011111",
        },
        follow_redirects=True,
    )
    assert updated.status_code == 200
    assert b"Your profile has been updated" in updated.data

    with app.app_context():
        user = User.query.filter_by(email="alice@example.com").first()
        assert user.full_name == "Alice Updated"
        assert user.phone == "9000011111"

