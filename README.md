# VYORA AI — Intelligent Citizen Grievance Classification, Prioritization & Smart Routing Platform

**Smart India Hackathon (PS-17)** | *Every Grievance Understood. Every Concern Routed. Every Citizen Heard.*

VYORA AI is an end-to-end multilingual citizen grievance intelligence platform powered by FastAPI, SQLAlchemy, Scikit-learn, Multilingual Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`), FAISS CPU, React, TypeScript, Tailwind CSS, Recharts, and Leaflet + OpenStreetMap.

---

## Core Capabilities

- **Multilingual & Code-Mixed Understanding**: Preserves original citizen submissions verbatim while understanding **English**, **Telugu (తెలుగు)**, and **Telugu-English (Tanglish)** code-mixed complaints.
- **Hybrid AI Department Classification**: Combines calibrated Scikit-learn predictions on multilingual embeddings with civic domain rules across 10 extensible government departments, routing low-confidence submissions to manual verification.
- **Urgency & Safety Priority Engine**: Assigns `CRITICAL`, `HIGH`, `MEDIUM`, or `LOW` priority (`0–100` score) with explicit safety/emergency rules, multi-day duration escalation, and emergency service disclaimers.
- **Semantic Duplicate Detection (FAISS CPU)**: Links semantically similar complaints across English and Telugu/Tanglish considering locality, category, and recency—without auto-discarding citizen submissions.
- **Explainable AI (XAI)**: Shows detected language, confidence score, influential keywords, routing reasoning, and related grievances on every submission.
- **Bilingual Acknowledgements**: Generates English and Telugu acknowledgements with unique tracking IDs (`VY-2026-XXXXX`).
- **Configurable SLA & Escalation**: Tracks deadlines, highlights approaching/overdue cases, and supports automated escalation.
- **PII-Protected Officer & Admin Intelligence**: Role-based access control (`CITIZEN`, `OFFICER`, `ADMIN`), interactive Recharts analytics, anonymized Leaflet/OSM hotspot maps, duplicate confirmation queue, and real-DB PDF/CSV weekly report exports.
- **VYORA Intelligence Hub (Multilingual Text & Voice Assistants)**: Four role-specialized conversational assistants (`VYORA Citizen Companion`, `VYORA Grid Intelligence`, `VYORA Aqua Intelligence`, `VYORA District Intelligence`) integrated across `/hub` and the floating Hub panel, supporting Telugu/English/Tanglish voice transcription (`faster-whisper` CPU `int8` + browser fallback), editable transcripts, live SQLAlchemy queries, 5-month historical charts, and confirmed database actions.
- **VYORA GeoTrack (GPS & Map Location Intelligence)**: Optional three-mode Citizen location capture (**Use My Current Location** GPS with accuracy circle, **Select on Map** clickable/draggable pin, **Enter Manually** address/landmark/ward), Officer **GeoTrack Map** (`/geotrack`) with priority-coded pins, filters, directions, nearby/related incident links, and District Admin heatmap & coverage analytics.

---

## Project Structure

- `backend/app/` — FastAPI app, SQLAlchemy models, Pydantic schemas, JWT/bcrypt RBAC, AI/SLA/analytics/report services, and REST routes.
- `backend/seed/` — 10-department taxonomy, configurable SLA demonstration policies, and 24+ realistic multilingual demo grievances.
- `ml/` — NYC 311 (`erm2-nwe9`) sampler, CFPB transfer-experiment adapter, leak-free dataset preparation, and Scikit-learn + FAISS training/evaluation pipeline.
- `src/` — Verified NYC 311 Socrata API client (`NYC311Client`).
- `frontend/` — Vite + React + TypeScript + Tailwind CSS citizen portal, officer workspace, and district admin console.
- `tests/` — Pytest unit and integration tests for the NYC 311 client, multilingual AI pipeline, RBAC, PII protection, and reports.

---

## Quick Start

### 1. Environment Setup
Copy `.env.example` to `.env` and configure:
```env
NYC_311_APP_TOKEN=your_socrata_app_token
# Optional PostgreSQL URL (defaults to local SQLite vyora.db):
# DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/vyora
```

### 2. Backend & ML Pipeline
```powershell
pip install -r requirements.txt

# Optional: fetch controlled NYC 311 sample (2,500 records) and train/evaluate ML classifier
python ml/scripts/fetch_nyc311_sample.py --limit 2500
python ml/scripts/prepare_datasets.py
python ml/scripts/train_classifier.py

# Seed 24+ realistic multilingual demonstration grievances
python backend/seed/demo_data.py

# Start FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
uvicorn backend.app.main:app --reload --port 8000
```

### 3. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Demo Accounts
- **District Administrator**: `admin@vyora.gov.in` / `Admin@123`
- **Water Works Officer**: `water.officer@vyora.gov.in` / `Officer@123`
- **Electricity Officer**: `power.officer@vyora.gov.in` / `Officer@123`
- **Citizen**: `citizen@vyora.in` / `Citizen@123`

### 5. Run Tests
```powershell
python -m pytest -v
```

