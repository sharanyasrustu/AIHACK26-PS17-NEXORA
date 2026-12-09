"""Seed 24+ realistic multilingual demo grievances covering all hackathon scenarios."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import Base, SessionLocal, engine, ensure_geotrack_columns
from backend.app.models.grievance import Grievance, GrievanceHistory
from backend.app.models.user import User
from backend.app.schemas.grievance import GrievanceCreateRequest
from backend.app.services.routing_service import create_and_route_grievance
from backend.app.services.sla_service import ensure_utc
from backend.seed.taxonomy import seed_taxonomy_and_users


DEMO_GRIEVANCES: list[dict] = [
    # 1. English complaint about water supply
    {
        "district": "Hyderabad",
        "mandal": "Serilingampally",
        "locality": "Madhapur Phase 2",
        "latitude": 17.4486,
        "longitude": 78.3908,
        "subject": "No drinking water supply for three days",
        "description": "There is no drinking water supply in our street for three days. Elderly residents and families are facing severe difficulty.",
        "preferred_ack_language": "en",
        "days_ago": 2,
    },
    # 2. Telugu complaint about electricity
    {
        "district": "Rangareddy",
        "mandal": "Rajendranagar",
        "locality": "Attapur Main Road",
        "latitude": 17.3672,
        "longitude": 78.4265,
        "subject": "విద్యుత్ ట్రాన్స్‌ఫార్మర్ సమస్య",
        "description": "మా కాలనీలో రాత్రి నుండి కరెంట్ లేదు, ట్రాన్స్‌ఫార్మర్ పాడైంది మరియు వోల్టేజ్ హెచ్చుతగ్గులు ఉన్నాయి.",
        "preferred_ack_language": "te",
        "days_ago": 1,
    },
    # 3. Telugu-English mixed complaint about road damage
    {
        "district": "Hyderabad",
        "mandal": "Kukatpally",
        "locality": "KPHB Colony Road 4",
        "latitude": 17.4849,
        "longitude": 78.3996,
        "subject": "Road motham gunthalu padindi near bus stop",
        "description": "Maa colony road motham gunthalu padindi, rain vaste chala waterlogging avutundi and bike riders padipotunnaru.",
        "preferred_ack_language": "te",
        "days_ago": 3,
    },
    # 4. Transliterated Telugu complaint about streetlights
    {
        "district": "Medchal",
        "mandal": "Malkajgiri",
        "locality": "Neredmet Crossroads",
        "latitude": 17.4754,
        "longitude": 78.5326,
        "subject": "Street lights work avvatledu",
        "description": "Street lights work avvatledu, night time lo chala problem avutundi and commuters feel unsafe.",
        "preferred_ack_language": "en",
        "days_ago": 2,
    },
    # 5. Critical public safety / electrical hazard
    {
        "district": "Hyderabad",
        "mandal": "Amberpet",
        "locality": "Tilaknagar Junction",
        "latitude": 17.3921,
        "longitude": 78.5152,
        "subject": "Live wire sparking on fallen electric pole",
        "description": "A damaged electric pole is leaning near the school gate with a live wire sparking continuously creating fire danger.",
        "preferred_ack_language": "en",
        "days_ago": 0,
    },
    # 6a. Semantically similar complaint #1 (Water leakage, same locality)
    {
        "district": "Vijayawada",
        "mandal": "Vijayawada Central",
        "locality": "Benz Circle Main Road",
        "latitude": 16.4971,
        "longitude": 80.6542,
        "subject": "Water leakage near main road",
        "description": "Water leakage near the main road pipeline is wasting drinking water since yesterday.",
        "preferred_ack_language": "en",
        "days_ago": 1,
    },
    # 6b. Semantically similar complaint #2 (Tanglish, same locality -> triggers duplicate detection!)
    {
        "district": "Vijayawada",
        "mandal": "Vijayawada Central",
        "locality": "Benz Circle Main Road",
        "latitude": 16.4974,
        "longitude": 80.6545,
        "subject": "Main road daggara water pipe leak",
        "description": "Maa street main road daggara water pipe leak avutundi, chala neeru waste avutundi.",
        "preferred_ack_language": "te",
        "days_ago": 1,
    },
    # 6c. Semantically similar complaint #3 (English paraphrase, same locality)
    {
        "district": "Vijayawada",
        "mandal": "Vijayawada Central",
        "locality": "Benz Circle Main Road",
        "latitude": 16.4969,
        "longitude": 80.6539,
        "subject": "Pipeline leakage near Benz Circle main road",
        "description": "There is a pipeline leakage near the main road causing waterlogging on the roadside.",
        "preferred_ack_language": "en",
        "days_ago": 0,
    },
    # 7. Approaching SLA deadline & Overdue demo grievances
    {
        "district": "Warangal",
        "mandal": "Hanamkonda",
        "locality": "Subedari Market",
        "latitude": 17.9912,
        "longitude": 79.5511,
        "subject": "Contaminated drinking water supply",
        "description": "Sewage water appears mixed with drinking water tap supply in Subedari lane causing stomach illness.",
        "preferred_ack_language": "en",
        "days_ago": 1,
        "sla_hours_left": 3.5,
    },
    {
        "district": "Guntur",
        "mandal": "Guntur East",
        "locality": "Brodipet 4th Lane",
        "latitude": 16.3067,
        "longitude": 80.4365,
        "subject": "Unresolved transformer outage for 48 hours",
        "description": "Power outage continues due to burnt transformer fuse, severely impacting clinic and homes.",
        "preferred_ack_language": "en",
        "days_ago": 4,
        "force_overdue": True,
    },
    # 8. Successfully resolved grievances
    {
        "district": "Hyderabad",
        "mandal": "Khairatabad",
        "locality": "Banjara Hills Road 12",
        "latitude": 17.4126,
        "longitude": 78.4398,
        "subject": "Garbage collection missed for four days",
        "description": "Garbage has not been collected from colony bins for four days causing foul odor.",
        "preferred_ack_language": "en",
        "days_ago": 5,
        "resolve_after_hours": 18,
    },
    {
        "district": "Visakhapatnam",
        "mandal": "MVP Colony",
        "locality": "Sector 5 Park",
        "latitude": 17.7418,
        "longitude": 83.3342,
        "subject": "వీధి దీపాలు మరమ్మతు",
        "description": "మా వీధిలో వీధి దీపాలు వెలగడం లేదు, దయచేసి సరిచేయండి.",
        "preferred_ack_language": "te",
        "days_ago": 6,
        "resolve_after_hours": 22,
    },
    # Additional realistic coverage across all 10 departments & districts
    {
        "district": "Hyderabad",
        "mandal": "Charminar",
        "locality": "Shalibanda",
        "latitude": 17.3522,
        "longitude": 78.4744,
        "subject": "Dengue mosquito breeding and fogging request",
        "description": "Severe mosquito breeding in open stagnant drains; residents reporting dengue fever cases. Urgent fogging needed.",
        "preferred_ack_language": "en",
        "days_ago": 2,
    },
    {
        "district": "Hyderabad",
        "mandal": "Charminar",
        "locality": "Shalibanda",
        "latitude": 17.3528,
        "longitude": 78.4749,
        "subject": "Drainage overflow near primary health center",
        "description": "Colony lo drainage overflow avutundi and mosquito breeding chala ekkuva undi.",
        "preferred_ack_language": "te",
        "days_ago": 1,
    },
    {
        "district": "Rangareddy",
        "mandal": "Shamshabad",
        "locality": "Airport Approach Colony",
        "latitude": 17.2591,
        "longitude": 78.3958,
        "subject": "Night patrolling request for safety",
        "description": "Repeated theft incidents and dark streets; citizens request night police patrolling.",
        "preferred_ack_language": "en",
        "days_ago": 2,
        "resolve_after_hours": 14,
    },
    {
        "district": "Tirupati",
        "mandal": "Tirupati Urban",
        "locality": "SV Nagar",
        "latitude": 13.6352,
        "longitude": 79.4235,
        "subject": "Government school roof leaking in classrooms",
        "description": "ప్రభుత్వ పాఠశాలలో తరగతి గది పైకప్పు కారుతోంది మరియు తాగునీటి సౌకర్యం లేదు.",
        "preferred_ack_language": "te",
        "days_ago": 3,
    },
    {
        "district": "Karimnagar",
        "mandal": "Karimnagar Rural",
        "locality": "Padmanagar",
        "latitude": 18.4386,
        "longitude": 79.1288,
        "subject": "Mandal office ration card & certificate delay",
        "description": "Mandal revenue office lo ration card and income certificate verification two months nunchi pending undi.",
        "preferred_ack_language": "en",
        "days_ago": 4,
    },
    {
        "district": "Nizamabad",
        "mandal": "Bodhan",
        "locality": "Bus Stand Road",
        "latitude": 18.6625,
        "longitude": 77.9012,
        "subject": "Morning RTC bus frequency insufficient",
        "description": "Morning time lo RTC bassu ravadam ledu, students and office commuters ki chala problem avutundi.",
        "preferred_ack_language": "te",
        "days_ago": 2,
        "resolve_after_hours": 28,
    },
    {
        "district": "Medchal",
        "mandal": "Uppal",
        "locality": "Uppal Depot Circle",
        "latitude": 17.4058,
        "longitude": 78.5591,
        "subject": "Traffic signal malfunction causing congestion",
        "description": "Main junction traffic signal is not functioning since morning creating accident risk.",
        "preferred_ack_language": "en",
        "days_ago": 1,
    },
    {
        "district": "Hyderabad",
        "mandal": "Secunderabad",
        "locality": "Tarnaka Park Lane",
        "latitude": 17.4281,
        "longitude": 78.5318,
        "subject": "Stray dog menace near children playground",
        "description": "Stray dogs menacing pedestrians near municipal park gate; park benches are also broken.",
        "preferred_ack_language": "en",
        "days_ago": 3,
    },
    {
        "district": "Visakhapatnam",
        "mandal": "Gajuwaka",
        "locality": "Steel Plant Main Gate",
        "latitude": 17.6868,
        "longitude": 83.2185,
        "subject": "Open plastic burning causing toxic smoke",
        "description": "Illegal dumping and burning of plastic waste near residential quarters causing severe air pollution.",
        "preferred_ack_language": "en",
        "days_ago": 1,
    },
    {
        "district": "Hyderabad",
        "mandal": "Secunderabad",
        "locality": "Paradise Junction",
        "latitude": 17.4418,
        "longitude": 78.4879,
        "subject": "Fallen tree blocking road after storm",
        "description": "A large fallen tree branch is blocking two traffic lanes near Paradise Junction.",
        "preferred_ack_language": "en",
        "days_ago": 0,
    },
    {
        "district": "Warangal",
        "mandal": "Kazipet",
        "locality": "Railway Colony",
        "latitude": 17.9776,
        "longitude": 79.5122,
        "subject": "Water supply pipeline burst",
        "description": "Drinking water pipeline damaged near railway colony road causing low pressure.",
        "preferred_ack_language": "en",
        "days_ago": 2,
        "resolve_after_hours": 16,
    },
    {
        "district": "Hyderabad",
        "mandal": "Kukatpally",
        "locality": "KPHB Colony Road 4",
        "latitude": 17.4852,
        "longitude": 78.4001,
        "subject": "Bridge culvert cracks and deep potholes",
        "description": "Road potholes and culvert cracks worsening daily near KPHB main road.",
        "preferred_ack_language": "en",
        "days_ago": 1,
    },
    # Unmapped complaints (manual address only, no GPS)
    {
        "district": "Hyderabad",
        "mandal": "Malakpet",
        "locality": "Dilsukhnagar Bus Depot Lane",
        "location_address": "House No 16-4, Near Old Post Office Lane",
        "landmark": "Opposite Government Primary School",
        "ward": "Ward 24",
        "subject": "Low water pressure in morning supply",
        "description": "Morning tap water pressure is very low for the last four days.",
        "preferred_ack_language": "en",
        "days_ago": 1,
    },
    {
        "district": "Rangareddy",
        "mandal": "Rajendranagar",
        "locality": "Attapur Pillar 142",
        "location_address": "Main Market Road, Pillar 142",
        "landmark": "Near SBI ATM",
        "ward": "Ward 11",
        "subject": "Flickering streetlight pole near market",
        "description": "Three streetlights flickering continuously near market entrance.",
        "preferred_ack_language": "en",
        "days_ago": 0,
    },
]


def seed_demo_grievances(db: Session, *, try_transformer: bool = True) -> int:
    """Seed realistic multilingual demo grievances if database has none yet."""
    existing_count = db.scalar(select(func.count(Grievance.id))) or 0
    if existing_count > 0:
        return 0

    seed_taxonomy_and_users(db)
    citizen = db.scalar(select(User).where(User.email == "citizen@vyora.in"))
    now = datetime.now(timezone.utc)
    created_total = 0

    for item in DEMO_GRIEVANCES:
        payload = GrievanceCreateRequest(
            citizen_name="Demo Citizen",
            citizen_contact="citizen@vyora.in",
            district=item["district"],
            mandal=item["mandal"],
            locality=item["locality"],
            location_address=item.get("location_address"),
            landmark=item.get("landmark"),
            ward=item.get("ward"),
            latitude=item.get("latitude"),
            longitude=item.get("longitude"),
            location_source="MAP" if item.get("latitude") is not None else "MANUAL",
            subject=item["subject"],
            description=item["description"],
            preferred_ack_language=item.get("preferred_ack_language", "en"),
        )
        g = create_and_route_grievance(
            db,
            payload,
            citizen_user=citizen,
            try_transformer=try_transformer,
        )

        days_ago = item.get("days_ago", 0)
        created_ts = now - timedelta(days=days_ago, hours=2)
        g.created_at = created_ts
        if g.assigned_at:
            g.assigned_at = created_ts

        if item.get("force_overdue"):
            g.sla_deadline = now - timedelta(hours=5)
            g.status = "ESCALATED"
            db.add(
                GrievanceHistory(
                    grievance_id=g.id,
                    from_status="ASSIGNED",
                    to_status="ESCALATED",
                    remarks="Automatically escalated after SLA deadline expired.",
                    created_at=now - timedelta(hours=4),
                )
            )
        elif "sla_hours_left" in item:
            g.sla_deadline = now + timedelta(hours=float(item["sla_hours_left"]))
            g.status = "IN_PROGRESS"
            db.add(
                GrievanceHistory(
                    grievance_id=g.id,
                    from_status="ASSIGNED",
                    to_status="IN_PROGRESS",
                    remarks="Field team dispatched for urgent inspection.",
                    created_at=created_ts + timedelta(hours=2),
                )
            )
        elif "resolve_after_hours" in item:
            res_hrs = float(item["resolve_after_hours"])
            res_ts = created_ts + timedelta(hours=res_hrs)
            g.status = "RESOLVED"
            g.resolved_at = res_ts
            g.sla_deadline = created_ts + timedelta(hours=72)
            db.add(
                GrievanceHistory(
                    grievance_id=g.id,
                    from_status="ASSIGNED",
                    to_status="IN_PROGRESS",
                    remarks="Technician team assigned on site.",
                    created_at=created_ts + timedelta(hours=3),
                )
            )
            db.add(
                GrievanceHistory(
                    grievance_id=g.id,
                    from_status="IN_PROGRESS",
                    to_status="RESOLVED",
                    remarks="Issue rectified and verified with local ward supervisor.",
                    created_at=res_ts,
                )
            )
        else:
            # Keep normal SLA relative to backdated creation
            deadline_utc = ensure_utc(g.sla_deadline)
            if deadline_utc is not None:
                delta = deadline_utc - now
                g.sla_deadline = created_ts + max(delta, timedelta(hours=24))

        db.commit()
        created_total += 1

    return created_total


HISTORICAL_DEMO_GRIEVANCES: list[dict] = [
    # 5 months ago - Water & Electricity (including Kurnool leakage for officer demo query)
    {
        "district": "Kurnool",
        "mandal": "Kurnool Urban",
        "locality": "Budhavarapeta Main Road",
        "latitude": 15.8281,
        "longitude": 78.0373,
        "subject": "Main pipeline water leakage near Budhavarapeta",
        "description": "Water leakage from main distribution pipeline wasting drinking water.",
        "days_ago": 145,
        "resolve_after_hours": 30,
    },
    {
        "district": "Kurnool",
        "mandal": "Kurnool Urban",
        "locality": "Nandyal Checkpost",
        "latitude": 15.8155,
        "longitude": 78.0491,
        "subject": "Water pipe leak near checkpost junction",
        "description": "Maa street main road daggara water pipe leak avutundi.",
        "days_ago": 115,
        "resolve_after_hours": 24,
    },
    {
        "district": "Kurnool",
        "mandal": "Adoni",
        "locality": "Arts College Road",
        "latitude": 15.6279,
        "longitude": 77.2747,
        "subject": "Pipeline leakage and low water pressure",
        "description": "Drinking water pipeline leakage causing low pressure in ward 12.",
        "days_ago": 72,
    },
    {
        "district": "Hyderabad",
        "mandal": "Kukatpally",
        "locality": "JNTU Crossroads",
        "latitude": 17.4933,
        "longitude": 78.3914,
        "subject": "Transformer failure causing power outage",
        "description": "Distribution transformer failed causing night power outage in colony.",
        "days_ago": 140,
        "resolve_after_hours": 14,
    },
    {
        "district": "Rangareddy",
        "mandal": "LB Nagar",
        "locality": "Vanasthalipuram",
        "latitude": 17.3292,
        "longitude": 78.5678,
        "subject": "Damaged electric pole and streetlight outage",
        "description": "Streetlights not working and electric pole tilted after windstorm.",
        "days_ago": 108,
        "resolve_after_hours": 20,
    },
    {
        "district": "Warangal",
        "mandal": "Hanamkonda",
        "locality": "Nakkalagutta",
        "latitude": 17.9998,
        "longitude": 79.5582,
        "subject": "Transformer voltage fluctuation and outage",
        "description": "Transformer sparking and frequent power cuts in evening hours.",
        "days_ago": 78,
        "resolve_after_hours": 18,
    },
    {
        "district": "Hyderabad",
        "mandal": "Amberpet",
        "locality": "Ramanthapur",
        "latitude": 17.3905,
        "longitude": 78.5364,
        "subject": "Streetlight malfunction on main corridor",
        "description": "Street lights work avvatledu night time lo chala problem avutundi.",
        "days_ago": 44,
        "resolve_after_hours": 26,
    },
    {
        "district": "Vijayawada",
        "mandal": "Patamata",
        "locality": "Auto Nagar",
        "latitude": 16.4944,
        "longitude": 80.6682,
        "subject": "Contaminated water supply complaint",
        "description": "Dirty water with foul odor coming from colony tap pipeline.",
        "days_ago": 42,
        "resolve_after_hours": 16,
    },
    {
        "district": "Hyderabad",
        "mandal": "Secunderabad",
        "locality": "Begumpet",
        "latitude": 17.4447,
        "longitude": 78.4664,
        "subject": "Road potholes after monsoon",
        "description": "Deep road potholes and waterlogging near Begumpet flyover.",
        "days_ago": 95,
        "resolve_after_hours": 48,
    },
    {
        "district": "Visakhapatnam",
        "mandal": "Bheemunipatnam",
        "locality": "Rushikonda",
        "latitude": 17.7815,
        "longitude": 83.3853,
        "subject": "Uncollected garbage dump near beach road",
        "description": "Garbage bins overflowing for 5 days causing sanitation issue.",
        "days_ago": 35,
        "resolve_after_hours": 24,
    },
]


def seed_historical_demo_grievances(db: Session, *, try_transformer: bool = True) -> int:
    """Idempotently add 1-5 month historical records so multi-month analytics use real DB timestamps."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=20)
    old_count = db.scalar(select(func.count(Grievance.id)).where(Grievance.created_at < cutoff)) or 0
    if old_count > 0:
        return 0

    seed_taxonomy_and_users(db)
    citizen = db.scalar(select(User).where(User.email == "citizen@vyora.in"))
    created_total = 0

    for item in HISTORICAL_DEMO_GRIEVANCES:
        payload = GrievanceCreateRequest(
            citizen_name="Demo Citizen",
            citizen_contact="citizen@vyora.in",
            district=item["district"],
            mandal=item["mandal"],
            locality=item["locality"],
            latitude=item.get("latitude"),
            longitude=item.get("longitude"),
            subject=item["subject"],
            description=item["description"],
            preferred_ack_language="en",
        )
        g = create_and_route_grievance(db, payload, citizen_user=citizen, try_transformer=try_transformer)
        created_ts = now - timedelta(days=item["days_ago"])
        g.created_at = created_ts
        if g.assigned_at:
            g.assigned_at = created_ts
        if "resolve_after_hours" in item:
            res_ts = created_ts + timedelta(hours=float(item["resolve_after_hours"]))
            g.status = "RESOLVED"
            g.resolved_at = res_ts
            g.sla_deadline = created_ts + timedelta(hours=72)
            db.add(
                GrievanceHistory(
                    grievance_id=g.id,
                    from_status="ASSIGNED",
                    to_status="RESOLVED",
                    remarks="Resolved within SLA during monthly operations.",
                    created_at=res_ts,
                )
            )
        else:
            g.sla_deadline = created_ts + timedelta(hours=48)
        db.commit()
        created_total += 1

    return created_total


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    ensure_geotrack_columns(engine)
    session = SessionLocal()
    try:
        count = seed_demo_grievances(session, try_transformer=True)
        hist_count = seed_historical_demo_grievances(session, try_transformer=True)
        print(f"Seeded {count} current + {hist_count} historical demo grievances.")
    finally:
        session.close()

