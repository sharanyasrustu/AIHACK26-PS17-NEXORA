"""End-to-end tests for VYORA GeoTrack location submission, officer map, analytics, and privacy."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, ensure_geotrack_columns, get_db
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

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)


@pytest.fixture()
def geo_env(monkeypatch):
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


def test_geotrack_submission_modes_validation_and_privacy(geo_env):
    client = geo_env
    cit_hdr = _login(client, "citizen@vyora.in", "Citizen@123")

    # 1. Unauthenticated user cannot attach GPS/Map coordinates
    unauth_gps = client.post(
        "/api/grievances",
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur",
            "latitude": 17.4486,
            "longitude": 78.3908,
            "location_source": "GPS",
            "subject": "Water leak",
            "description": "Water pipeline leaking on street.",
        },
    )
    assert unauth_gps.status_code == 401

    # 2. Invalid coordinates rejected (latitude > 90)
    bad_coords = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur",
            "latitude": 120.5,
            "longitude": 78.3908,
            "subject": "Water leak",
            "description": "Water pipeline leaking on street.",
        },
    )
    assert bad_coords.status_code == 422

    # 3. Authenticated Citizen submits with GPS coordinates
    gps_res = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur Phase 2",
            "location_address": "Plot 44, Image Hospital Lane",
            "landmark": "Near Metro Pillar 1750",
            "ward": "Ward 105",
            "latitude": 17.448612,
            "longitude": 78.390845,
            "gps_accuracy": 14.0,
            "location_source": "GPS",
            "subject": "Water pipeline leakage",
            "description": "Drinking water pipeline leaking heavily near road.",
        },
    )
    assert gps_res.status_code == 201
    gps_body = gps_res.json()
    assert gps_body["latitude"] == 17.448612
    assert gps_body["longitude"] == 78.390845
    assert gps_body["gps_accuracy"] == 14.0
    assert gps_body["location_source"] == "GPS"

    # Public unauthenticated tracking must NOT expose precise coordinates or street address
    pub_track = client.get(f"/api/grievances/track/{gps_body['tracking_id']}")
    assert pub_track.status_code == 200
    assert pub_track.json()["latitude"] is None
    assert pub_track.json()["longitude"] is None
    assert pub_track.json()["location_address"] is None

    # 4. Authenticated Citizen submits via MAP pin nearby (~150m away)
    map_res = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur Phase 2",
            "latitude": 17.4495,
            "longitude": 78.3915,
            "location_source": "MAP",
            "subject": "Water pipe leak nearby",
            "description": "Water leakage near main road pipe.",
        },
    )
    assert map_res.status_code == 201
    assert map_res.json()["location_source"] == "MAP"

    # 5. Citizen submits MANUAL address without GPS -> NULL coordinates preserved (no fake coords)
    manual_res = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Malakpet",
            "locality": "Dilsukhnagar",
            "location_address": "Lane 3 near bus stop",
            "landmark": "Opposite Bank",
            "ward": "Ward 24",
            "subject": "No drinking water supply",
            "description": "There is no drinking water supply in our street for three days.",
        },
    )
    assert manual_res.status_code == 201
    assert manual_res.json()["latitude"] is None
    assert manual_res.json()["longitude"] is None
    assert manual_res.json()["location_source"] == "MANUAL"

    # 6. Another citizen cannot update someone else's location
    other_reg = client.post(
        "/api/auth/register",
        json={"name": "Other", "email": "other.geo@vyora.in", "password": "Password@123"},
    )
    other_hdr = {"Authorization": f"Bearer {other_reg.json()['access_token']}"}
    forbid_loc = client.patch(
        f"/api/grievances/{gps_body['id']}/location",
        headers=other_hdr,
        json={"latitude": 17.4, "longitude": 78.4, "location_source": "MAP"},
    )
    assert forbid_loc.status_code == 403


def test_officer_geotrack_map_filters_related_and_admin_analytics(geo_env):
    client = geo_env
    cit_hdr = _login(client, "citizen@vyora.in", "Citizen@123")
    water_hdr = _login(client, "water.officer@vyora.gov.in", "Officer@123")
    elec_hdr = _login(client, "power.officer@vyora.gov.in", "Officer@123")
    admin_hdr = _login(client, "admin@vyora.gov.in", "Admin@123")

    # Seed 2 mapped Water complaints, 1 unmapped Water complaint, and 1 mapped Electricity complaint
    w1 = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur",
            "latitude": 17.4486,
            "longitude": 78.3908,
            "location_source": "GPS",
            "subject": "Contaminated water supply",
            "description": "Contaminated drinking water mixed with sewage in street.",
        },
    ).json()
    client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Serilingampally",
            "locality": "Madhapur",
            "latitude": 17.4492,
            "longitude": 78.3912,
            "location_source": "MAP",
            "subject": "Water pipe leakage",
            "description": "Water pipeline leaking near Madhapur junction.",
        },
    )
    client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Hyderabad",
            "mandal": "Malakpet",
            "locality": "Dilsukhnagar",
            "location_address": "Street 5",
            "subject": "Low water pressure",
            "description": "No drinking water supply since morning.",
        },
    )
    e1 = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "district": "Medchal",
            "mandal": "Malkajgiri",
            "locality": "Neredmet",
            "latitude": 17.4754,
            "longitude": 78.5326,
            "location_source": "GPS",
            "subject": "Live wire sparking",
            "description": "Live wire sparking on electric pole near school.",
        },
    ).json()

    # Unauthorized citizen cannot access GeoTrack officer/admin endpoints
    assert client.get("/api/geotrack/complaints", headers=cit_hdr).status_code == 403
    assert client.get("/api/geotrack/analytics", headers=water_hdr).status_code == 403

    # Water officer sees only Water mapped (2) and unmapped (1)
    w_geo = client.get("/api/geotrack/complaints", headers=water_hdr)
    assert w_geo.status_code == 200
    w_data = w_geo.json()
    assert w_data["summary"]["with_location"] == 2
    assert w_data["summary"]["without_location"] == 1
    assert all(i["department_code"] == "WATER" for i in w_data["mapped_complaints"])

    # Filter by CRITICAL priority
    w_crit = client.get("/api/geotrack/complaints?priority=CRITICAL", headers=water_hdr).json()
    assert w_crit["summary"]["with_location"] == 1

    # Related / nearby incidents within 500m
    rel = client.get(f"/api/geotrack/related/{w1['tracking_id']}", headers=water_hdr)
    assert rel.status_code == 200
    assert (
        len(rel.json()["linked_duplicates"]) + len(rel.json()["nearby_complaints"]) >= 1
    )
    assert "proximity alone does not confirm" in rel.json()["proximity_disclaimer"].lower()

    # Electricity officer cannot view Water complaint's related geo details
    assert (
        client.get(f"/api/geotrack/related/{w1['tracking_id']}", headers=elec_hdr).status_code == 403
    )
    assert e1["tracking_id"]

    # Admin location analytics
    adm = client.get("/api/geotrack/analytics", headers=admin_hdr)
    assert adm.status_code == 200
    adm_data = adm.json()
    assert adm_data["total_complaints"] == 4
    assert adm_data["with_location_count"] == 3
    assert adm_data["without_location_count"] == 1
    assert len(adm_data["heatmap_points"]) == 3
    assert len(adm_data["recurring_locations"]) >= 1


def test_safe_schema_migration_adds_geotrack_columns():
    eng = create_engine("sqlite:///:memory:")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE grievances (id INTEGER PRIMARY KEY, tracking_id VARCHAR(32), district VARCHAR(100))"
            )
        )
        conn.execute(
            text("INSERT INTO grievances (id, tracking_id, district) VALUES (1, 'VY-2026-00001', 'Hyderabad')")
        )
    ensure_geotrack_columns(eng)
    cols = {c["name"] for c in inspect(eng).get_columns("grievances")}
    assert {"location_address", "landmark", "ward", "gps_accuracy", "location_source"}.issubset(cols)
    with eng.connect() as conn:
        row = conn.execute(text("SELECT tracking_id FROM grievances WHERE id = 1")).fetchone()
        assert row is not None and row[0] == "VY-2026-00001"

