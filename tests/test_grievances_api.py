"""End-to-end FastAPI tests for auth, RBAC, PII protection, SLA, and weekly reports."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.seed.taxonomy import seed_taxonomy_and_users


class SyncASGITestClient:
    """In-process ASGI client avoiding Starlette blocking-portal thread deadlocks."""

    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("VYORA_OFFLINE_EMBEDDINGS", "1")
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_taxonomy_and_users(db)
    db.close()

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield SyncASGITestClient(app)
    app.dependency_overrides.clear()


def _login(client: SyncASGITestClient, email: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_submit_track_and_pii_protection(client: SyncASGITestClient):
    res = client.post(
        "/api/grievances",
        json={
            "citizen_name": "Ravi Kumar",
            "citizen_contact": "9876543210",
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur",
            "subject": "No drinking water supply",
            "description": "There is no drinking water supply in our street for three days.",
            "preferred_ack_language": "te",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["tracking_id"].startswith("VY-")
    assert body["assigned_department_name"] == "Water Supply and Sanitation"
    assert "citizen_name" not in body
    assert "citizen_contact" not in body
    assert "Ravi Kumar" not in str(body)
    assert "9876543210" not in str(body)
    assert "మీ ఫిర్యాదు" in body["acknowledgement_text"]

    track_res = client.get(f"/api/grievances/track/{body['tracking_id']}")
    assert track_res.status_code == 200
    assert track_res.json()["tracking_id"] == body["tracking_id"]


def test_rbac_officer_and_admin_endpoints(client: SyncASGITestClient):
    assert client.get("/api/grievances").status_code == 401

    citizen_token = _login(client, "citizen@vyora.in", "Citizen@123")
    assert (
        client.get("/api/grievances", headers={"Authorization": f"Bearer {citizen_token}"}).status_code
        == 403
    )

    admin_token = _login(client, "admin@vyora.gov.in", "Admin@123")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    client.post(
        "/api/grievances",
        json={
            "district": "Medchal",
            "mandal": "Malkajgiri",
            "locality": "Neredmet",
            "subject": "Streetlights off",
            "description": "Street lights work avvatledu, night time lo chala problem avutundi.",
            "preferred_ack_language": "en",
        },
    )

    list_res = client.get("/api/grievances", headers=admin_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 1

    rep_res = client.get("/api/reports/weekly", headers=admin_headers)
    assert rep_res.status_code == 200
    assert rep_res.json()["total_grievances"] >= 1

    csv_res = client.get("/api/reports/export?format=csv", headers=admin_headers)
    assert csv_res.status_code == 200
    assert "VYORA AI Weekly Administrative Report" in csv_res.text

    pdf_res = client.get("/api/reports/export?format=pdf", headers=admin_headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")
