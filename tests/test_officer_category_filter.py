"""Tests for the Officer Operations Workspace server-side category dropdown filter."""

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
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                return await c.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)


@pytest.fixture()
def officer_env(monkeypatch):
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


def _login(client: SyncASGITestClient, email: str, pw: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_officer_category_filter_all_seven_scenarios(officer_env):
    client = officer_env
    admin_hdr = _login(client, "admin@vyora.gov.in", "Admin@123")
    water_hdr = _login(client, "water.officer@vyora.gov.in", "Officer@123")

    # Seed complaints across Water Supply and Electricity with distinct priorities & localities
    g1 = client.post(
        "/api/grievances",
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur",
            "subject": "Contaminated water in colony",
            "description": "Contaminated drinking water mixed with sewage.",
        },
    ).json()
    client.post(
        "/api/grievances",
        json={
            "district": "Hyderabad",
            "mandal": "Kukatpally",
            "locality": "KPHB",
            "subject": "Low tap water supply",
            "description": "No drinking water supply in our street for three days.",
        },
    )
    g3 = client.post(
        "/api/grievances",
        json={
            "district": "Medchal",
            "mandal": "Malkajgiri",
            "locality": "Neredmet",
            "subject": "Live wire sparking",
            "description": "Live wire sparking on damaged electric pole near school.",
        },
    ).json()

    # Transition both CRITICAL grievances to IN_PROGRESS via status endpoint
    client.request(
        "PATCH",
        f"/api/grievances/{g1['id']}/status",
        headers=admin_hdr,
        json={"status": "IN_PROGRESS", "remarks": "Testing"},
    )
    client.request(
        "PATCH",
        f"/api/grievances/{g3['id']}/status",
        headers=admin_hdr,
        json={"status": "IN_PROGRESS", "remarks": "Testing"},
    )

    # Dynamic DB categories returned from /api/departments (no duplicates, active only)
    depts = client.get("/api/departments").json()
    cat_names = [d["name"] for d in depts if d["is_active"]]
    assert "Water Supply and Sanitation" in cat_names
    assert "Electricity Department" in cat_names
    assert len(cat_names) == len(set(cat_names))

    # 1. All Categories (no category param) displays every authorized complaint
    all_admin = client.get("/api/grievances", headers=admin_hdr).json()
    assert all_admin["total"] == 3

    # 2. Selecting Water Supply displays only matching complaints
    water_only = client.get(
        "/api/grievances?category=Water+Supply+and+Sanitation", headers=admin_hdr
    ).json()
    assert water_only["total"] == 2
    assert all(
        item["assigned_department_name"] == "Water Supply and Sanitation"
        for item in water_only["items"]
    )

    # 3. Selecting Electricity displays only matching complaints (and respects Water Officer RBAC)
    elec_only = client.get(
        "/api/grievances?category=Electricity+Department", headers=admin_hdr
    ).json()
    assert elec_only["total"] == 1
    assert elec_only["items"][0]["assigned_department_name"] == "Electricity Department"

    water_officer_cross = client.get(
        "/api/grievances?category=Electricity+Department", headers=water_hdr
    ).json()
    assert water_officer_cross["total"] == 0

    # 4. Category works together with Priority and Status
    water_crit = client.get(
        "/api/grievances?category=Water+Supply+and+Sanitation&priority=CRITICAL&status=IN_PROGRESS",
        headers=admin_hdr,
    ).json()
    assert water_crit["total"] == 1
    assert water_crit["items"][0]["subject"] == "Contaminated water in colony"

    # 5. Search works alongside category filtering
    water_search = client.get(
        "/api/grievances?category=Water+Supply+and+Sanitation&search=KPHB",
        headers=admin_hdr,
    ).json()
    assert water_search["total"] == 1
    assert water_search["items"][0]["locality"] == "KPHB"

    # 6. Resetting category back to empty restores all authorized complaints while keeping other filters
    crit_all_cats = client.get(
        "/api/grievances?category=&priority=CRITICAL&status=IN_PROGRESS",
        headers=admin_hdr,
    ).json()
    assert crit_all_cats["total"] == 2

