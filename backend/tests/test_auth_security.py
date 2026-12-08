from __future__ import annotations

from tests.conftest import signup_and_login


def test_public_admin_registration_blocked_and_logged(client):
    resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Malicious Admin",
            "email": "evil_admin@example.com",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "organization_name": "Evil Org",
            "role": "administrator",
            "terms_accepted": True,
        },
    )
    assert resp.status_code == 403
    assert "Administrator accounts cannot be created" in resp.json()["detail"]


def test_signup_login_refresh_rotation_and_reuse_detection(client):
    auth = signup_and_login(client, email="analyst1@example.com", role="research_analyst")
    access1 = auth["access_token"]
    refresh1 = auth["refresh_token"]

    # Profile accessible
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {access1}"})
    assert me.status_code == 200
    assert me.json()["primary_role"] == "research_analyst"

    # Refresh token rotation works
    ref_resp = client.post("/api/auth/refresh", json={"refresh_token": refresh1})
    assert ref_resp.status_code == 200
    refresh2 = ref_resp.json()["refresh_token"]
    access2 = ref_resp.json()["access_token"]
    assert refresh2 != refresh1

    # Replaying old refresh1 triggers token reuse detection & revokes session
    replay = client.post("/api/auth/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401
    assert "reuse detected" in replay.json()["detail"].lower()

    # Access token from revoked session must now fail
    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {access2}"})
    assert me_after.status_code == 401


def test_account_lockout_after_failed_attempts(client):
    signup_and_login(client, email="lockout_user@example.com", role="researcher")

    for _ in range(5):
        fail = client.post(
            "/api/auth/login",
            json={"email": "lockout_user@example.com", "password": "WrongPassword999!"},
        )
        assert fail.status_code == 401

    locked = client.post(
        "/api/auth/login",
        json={"email": "lockout_user@example.com", "password": "SecurePass123!"},
    )
    assert locked.status_code == 423
    assert "locked" in locked.json()["detail"].lower()


def test_password_reset_flow(client):
    signup_and_login(client, email="reset_user@example.com", role="researcher")
    fp = client.post("/api/auth/forgot-password", json={"email": "reset_user@example.com"})
    assert fp.status_code == 200
    token = fp.json()["dev_reset_token"]
    assert token

    rp = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "NewStrongPassword123!",
            "confirm_password": "NewStrongPassword123!",
        },
    )
    assert rp.status_code == 200

    login_new = client.post(
        "/api/auth/login",
        json={"email": "reset_user@example.com", "password": "NewStrongPassword123!"},
    )
    assert login_new.status_code == 200


def test_weak_password_validation_returns_422_not_500(client):
    resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Weak Pass User",
            "email": "weakpass@example.com",
            "password": "12345678",
            "confirm_password": "12345678",
            "organization_name": "Test Org",
            "role": "researcher",
            "terms_accepted": True,
        },
    )
    assert resp.status_code == 422
    assert "uppercase" in resp.json()["detail"].lower()


def test_smtp_verification_email_sender_uses_configured_from_address(monkeypatch):
    from app.core.config import get_settings
    from app.services.auth_service import send_verification_email

    sent_messages = []

    class DummySMTP:
        def __init__(self, host, port, timeout=15):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def login(self, user, password):
            self.logged_in = (user, password)

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "lankasrividya07@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-app-password")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "lankasrividya07@gmail.com")
    get_settings.cache_clear()

    import smtplib
    monkeypatch.setattr(smtplib, "SMTP", DummySMTP)

    try:
        ok = send_verification_email("recipient@example.com", "Test User", "sample-verify-token")
        assert ok is True
        assert len(sent_messages) == 1
        assert "lankasrividya07@gmail.com" in sent_messages[0]["From"]
        assert sent_messages[0]["To"] == "recipient@example.com"
    finally:
        get_settings.cache_clear()
