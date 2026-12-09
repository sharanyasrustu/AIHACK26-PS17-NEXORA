"""Tests for multilingual NLP, hybrid classification, urgency engine, and duplicate detection."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.schemas.grievance import GrievanceCreateRequest
from backend.app.services.classification_service import GrievanceClassifierService
from backend.app.services.language_service import analyze_language
from backend.app.services.routing_service import create_and_route_grievance
from backend.app.services.urgency_service import assess_urgency
from backend.seed.taxonomy import seed_taxonomy_and_users


def _make_test_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    seed_taxonomy_and_users(db)
    return db


def test_language_detection_english_telugu_and_tanglish():
    en = analyze_language("There is no drinking water supply in our street for three days.")
    assert en.detected_language == "en"
    assert not en.is_code_mixed

    te = analyze_language("మా వీధిలో మూడు రోజులుగా తాగునీరు రావడం లేదు.")
    assert te.detected_language == "te"
    assert not te.is_code_mixed

    tanglish = analyze_language("Street lights work avvatledu, night time lo chala problem avutundi.")
    assert tanglish.detected_language == "te-en"
    assert tanglish.is_code_mixed
    assert "not working" in tanglish.normalized_text


def test_classification_multilingual_examples():
    clf = GrievanceClassifierService()

    water_en = clf.classify(
        "There is no drinking water supply in our street for three days.",
        try_transformer=False,
    )
    assert water_en.department_code == "WATER"

    water_te = clf.classify(
        "మా వీధిలో మూడు రోజులుగా తాగునీరు రావడం లేదు.",
        try_transformer=False,
    )
    assert water_te.department_code == "WATER"

    elec_tanglish = clf.classify(
        "Street lights work avvatledu, night time lo chala problem avutundi.",
        try_transformer=False,
    )
    assert elec_tanglish.department_code == "ELECTRICITY"
    assert elec_tanglish.subcategory == "Streetlight malfunction"


def test_urgency_engine_critical_safety_and_disclaimer():
    urg = assess_urgency("Live wire sparking on fallen electric pole near school gate")
    assert urg.priority == "CRITICAL"
    assert urg.urgency_score >= 80.0
    assert "NOT a substitute for emergency services" in urg.emergency_disclaimer


def test_duplicate_detection_links_similar_local_complaints():
    db = _make_test_db()
    try:
        first = create_and_route_grievance(
            db,
            GrievanceCreateRequest(
                district="Vijayawada",
                mandal="Central",
                locality="Benz Circle Main Road",
                subject="Water leakage near main road",
                description="Water leakage near the main road pipeline.",
                preferred_ack_language="en",
            ),
            try_transformer=False,
        )
        second = create_and_route_grievance(
            db,
            GrievanceCreateRequest(
                district="Vijayawada",
                mandal="Central",
                locality="Benz Circle Main Road",
                subject="Main road daggara water pipe leak",
                description="Maa street main road daggara water pipe leak avutundi.",
                preferred_ack_language="te",
            ),
            try_transformer=False,
        )
        assert second.id != first.id
        assert second.assigned_department_id == first.assigned_department_id
        assert "మీ ఫిర్యాదు" in second.acknowledgement_text
    finally:
        db.close()

