from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app modules
_TEST_DIR = tempfile.mkdtemp(prefix="researchiq_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TEST_DIR) / 'test.db'}"
os.environ["CHROMA_PERSIST_DIR"] = str(Path(_TEST_DIR) / "chroma")
os.environ["UPLOAD_DIR"] = str(Path(_TEST_DIR) / "uploads")
os.environ["ENVIRONMENT"] = "development"
os.environ["DEV_SHOW_AUTH_TOKENS"] = "true"
os.environ["ALLOW_DEV_EXTRACTIVE_MODE"] = "true"
os.environ["RESEARCHIQ_TEST_EMBEDDINGS"] = "1"
os.environ["ADMIN_PROVISION_SECRET"] = "test-admin-provision-secret-123"
os.environ["RATE_LIMIT_PER_MINUTE"] = "500"
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "100"
os.environ["REDIS_URL"] = ""

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.database.base import Base  # noqa: E402
from app.database.seed import provision_administrator, seed_roles_and_permissions  # noqa: E402
from app.database.session import SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def init_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_roles_and_permissions(db)
        provision_administrator(
            db=db,
            email="admin@researchiq.org",
            full_name="Platform Admin",
            password="AdminStrongPassword123!",
            organization_name="Test Research Org",
            provision_secret="test-admin-provision-secret-123",
        )
    finally:
        db.close()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as tc:
        yield tc


def signup_and_login(
    client: TestClient,
    *,
    email: str,
    role: str = "researcher",
    org: str = "Test Research Org",
    password: str = "SecurePass123!",
) -> dict:
    resp = client.post(
        "/api/auth/signup",
        json={
            "full_name": f"Test {role}",
            "email": email,
            "password": password,
            "confirm_password": password,
            "organization_name": org,
            "role": role,
            "terms_accepted": True,
        },
    )
    assert resp.status_code == 201, resp.text
    verify_token = resp.json().get("dev_verification_token")
    if verify_token:
        v_resp = client.post("/api/auth/verify-email", json={"token": verify_token})
        assert v_resp.status_code == 200

    login_resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200, login_resp.text
    return login_resp.json()
