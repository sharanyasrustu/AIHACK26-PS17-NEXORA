"""Acceptance tests for automatic per-turn language detection and same-language voice responses."""

from __future__ import annotations

import asyncio
import re

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.schemas.grievance import GrievanceCreateRequest
from backend.app.services.routing_service import create_and_route_grievance
from backend.seed.taxonomy import seed_taxonomy_and_users

TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")


class SyncASGITestClient:
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                return await c.request(method, url, **kwargs)

        return asyncio.run(_call())

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)


@pytest.fixture()
def lang_env(monkeypatch):
    monkeypatch.setenv("VYORA_OFFLINE_EMBEDDINGS", "1")
    monkeypatch.setenv("VYORA_OFFLINE_STT", "1")
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_taxonomy_and_users(db)

    from backend.app.models.user import User

    citizen = db.query(User).filter(User.email == "citizen@vyora.in").first()
    create_and_route_grievance(
        db,
        GrievanceCreateRequest(
            district="Hyderabad",
            mandal="Serilingampally",
            locality="Ward 7",
            subject="No water supply",
            description="Water supply problem in Ward 7 for three days.",
            preferred_ack_language="en",
        ),
        citizen_user=citizen,
        try_transformer=False,
    )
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


def test_acceptance_cases_1_to_6_language_matching_and_switching(lang_env):
    client = lang_env
    cit_hdr = _login(client, "citizen@vyora.in", "Citizen@123")

    # 1. Telugu voice/text input -> Telugu text + te-IN TTS segments
    v1 = client.post(
        "/api/chat/voice",
        headers=cit_hdr,
        data={"client_transcript": "నా complaint status చెప్పండి."},
    )
    assert v1.status_code == 200
    b1 = v1.json()
    sid = b1["session_id"]
    msg1 = b1["assistant_message"]
    assert TELUGU_RE.search(msg1["message_text"])
    assert any(s["bcp47_lang"] == "te-IN" for s in msg1["structured_payload"]["tts_segments"])

    # 5. Telugu conversation followed by English -> immediate switch to English
    t2 = client.post(
        "/api/chat/message",
        headers=cit_hdr,
        json={"session_id": sid, "message": "When will it be resolved? Why is there a delay?"},
    )
    assert t2.status_code == 200
    msg2 = t2.json()["assistant_message"]
    assert msg2["detected_language"] == "en"
    assert not TELUGU_RE.search(msg2["message_text"])
    assert all(s["bcp47_lang"] == "en-IN" for s in msg2["structured_payload"]["tts_segments"])

    # 6. English conversation followed by Telugu -> immediate switch back to Telugu
    t3 = client.post(
        "/api/chat/message",
        headers=cit_hdr,
        json={"session_id": sid, "message": "మరి ఇంకా ఎందుకు delay అవుతోంది?"},
    )
    assert t3.status_code == 200
    msg3 = t3.json()["assistant_message"]
    assert TELUGU_RE.search(msg3["message_text"])
    assert any(s["bcp47_lang"] == "te-IN" for s in msg3["structured_payload"]["tts_segments"])

    # 2. Pure English input -> English text + en-IN only
    t4 = client.post(
        "/api/chat/message",
        headers=cit_hdr,
        json={"session_id": sid, "message": "Show my recent complaints"},
    )
    assert t4.status_code == 200
    msg4 = t4.json()["assistant_message"]
    assert msg4["detected_language"] == "en"
    assert all(s["bcp47_lang"] == "en-IN" for s in msg4["structured_payload"]["tts_segments"])

    # 3. Telugu-English mixed input -> pure Telugu response + te-IN voice only (no mixed voice)
    t5 = client.post(
        "/api/chat/message",
        headers=cit_hdr,
        json={"message": "Naa complaint VY-2026-00001 status enti?"},
    )
    assert t5.status_code == 200
    assert t5.json()["user_message"]["detected_language"] in ("te-en", "te-translit")
    msg5 = t5.json()["assistant_message"]
    assert msg5["detected_language"] == "te"
    assert TELUGU_RE.search(msg5["message_text"])
    segs5 = msg5["structured_payload"]["tts_segments"]
    assert all(s["bcp47_lang"] == "te-IN" for s in segs5)
    assert not any(s["bcp47_lang"] == "en-IN" for s in segs5)

    # 4. Telugu transliteration -> understood and replied in Telugu script
    t6 = client.post(
        "/api/chat/message",
        headers=cit_hdr,
        json={"message": "Na complaint status cheppandi"},
    )
    assert t6.status_code == 200
    msg6 = t6.json()["assistant_message"]
    assert msg6["detected_language"] == "te"
    assert TELUGU_RE.search(msg6["message_text"])


def test_officer_and_admin_telugu_db_queries_and_non_telugu_guard(lang_env):
    client = lang_env
    water_hdr = _login(client, "water.officer@vyora.gov.in", "Officer@123")
    elec_hdr = _login(client, "power.officer@vyora.gov.in", "Officer@123")
    admin_hdr = _login(client, "admin@vyora.gov.in", "Admin@123")

    # Water officer: Telugu 5-month DB query
    w_te = client.post(
        "/api/chat/message",
        headers=water_hdr,
        json={"message": "గత ఐదు నెలల్లో ఎన్ని water complaints వచ్చాయి?"},
    )
    assert w_te.status_code == 200
    w_msg = w_te.json()["assistant_message"]
    assert TELUGU_RE.search(w_msg["message_text"])
    assert w_msg["structured_payload"]["total_count"] >= 1

    # Water officer: Tanglish Ward 7 query
    w_tang = client.post(
        "/api/chat/message",
        headers=water_hdr,
        json={"message": "Ward 7 lo water problems ekkuva ayyaya?"},
    )
    assert w_tang.status_code == 200
    assert w_tang.json()["assistant_message"]["structured_payload"]["total_count"] == 1

    # Electricity officer: English query -> English reply
    e_en = client.post(
        "/api/chat/message",
        headers=elec_hdr,
        json={"message": "How many electricity complaints are pending?"},
    )
    assert e_en.status_code == 200
    assert e_en.json()["assistant_message"]["detected_language"] == "en"
    assert not TELUGU_RE.search(e_en.json()["assistant_message"]["message_text"])

    # Admin: Telugu overview query -> Telugu reply
    a_te = client.post(
        "/api/chat/message",
        headers=admin_hdr,
        json={"message": "జిల్లా నివేదిక ఇవ్వండి"},
    )
    assert a_te.status_code == 200
    assert TELUGU_RE.search(a_te.json()["assistant_message"]["message_text"])

    # Guard: Hindi Devanagari input must NOT silently assume Telugu
    other = client.post(
        "/api/chat/message",
        headers=admin_hdr,
        json={"message": "मेरी शिकायत की स्थिति क्या है"},
    )
    assert other.status_code == 200
    assert "English or Telugu" in other.json()["assistant_message"]["message_text"]

