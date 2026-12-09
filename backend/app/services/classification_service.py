"""Hybrid ML + rule-based civic grievance classification service."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from backend.app.config import settings
from backend.app.services.embedding_service import get_embedding_service
from backend.app.services.explainability_service import build_routing_explanation
from backend.app.services.language_service import LanguageAnalysis, analyze_language

logger = logging.getLogger(__name__)

# Domain rules covering English, Telugu script, and Tanglish phrases
DEPARTMENT_RULES: dict[str, dict[str, Any]] = {
    "WATER": {
        "name": "Water Supply and Sanitation",
        "keywords": [
            "water supply", "drinking water", "no water", "water leak", "water leakage",
            "pipeline", "pipe leak", "drainage", "sewage", "sewer", "contaminated water",
            "borewell", "tanker", "tap water", "dirty water", "taguneeru", "thaguneeru",
            "neeru", "neellu", "kaluva", "muri", "తాగునీరు", "నీరు", "డ్రైనేజీ", "కాలువ", "పైప్",
        ],
        "subcategories": {
            "No water supply": ["no water", "water supply", "drinking water", "taguneeru", "neeru ledu", "తాగునీరు", "రావడం లేదు"],
            "Contaminated water": ["contaminated", "dirty water", "sewage mix", "smell", "కలుషిత"],
            "Drainage problems": ["drainage", "sewage", "sewer", "kaluva", "muri", "డ్రైనేజీ", "కాలువ"],
            "Pipeline damage": ["pipeline", "pipe burst", "pipe damage", "broken pipe", "పైప్"],
            "Water leakage": ["leak", "leakage", "leaking", "leek"],
        },
        "default_sub": "No water supply",
    },
    "ELECTRICITY": {
        "name": "Electricity Department",
        "keywords": [
            "electricity", "power outage", "power cut", "no power", "no current", "current",
            "transformer", "electric pole", "street light", "streetlights", "streetlight",
            "street lights", "live wire", "short circuit", "voltage", "meter", "karent",
            "velugutaledu", "కరెంట్", "విద్యుత్", "వీధి దీపాలు", "ట్రాన్స్‌ఫార్మర్", "స్తంభం",
        ],
        "subcategories": {
            "Streetlight malfunction": ["street light", "streetlight", "streetlights", "street lights", "velugutaledu", "వీధి దీపాలు"],
            "Transformer issue": ["transformer", "ట్రాన్స్‌ఫార్మర్"],
            "Damaged electric poles": ["pole", "electric pole", "స్తంభం", "leaning pole"],
            "Electrical hazards": ["live wire", "spark", "short circuit", "shock", "hazard", "షార్ట్"],
            "Power outage": ["power outage", "power cut", "no power", "no current", "current", "కరెంట్", "విద్యుత్"],
        },
        "default_sub": "Power outage",
    },
    "ROADS": {
        "name": "Roads and Public Infrastructure",
        "keywords": [
            "road", "pothole", "potholes", "footpath", "sidewalk", "bridge", "culvert",
            "asphalt", "street damage", "waterlogging", "speed breaker", "signage",
            "guntha", "gunthalu", "rodd", "రోడ్డు", "గుంతలు", "వంతెన",
        ],
        "subcategories": {
            "Bridge or culvert hazard": ["bridge", "culvert", "crack", "collapse", "వంతెన"],
            "Waterlogging on road": ["waterlogging", "flooded road", "rainwater"],
            "Footpath encroachment": ["footpath", "sidewalk", "encroachment"],
            "Damaged signage": ["signage", "sign board", "board"],
            "Potholes and road damage": ["pothole", "potholes", "road", "guntha", "gunthalu", "రోడ్డు", "గుంతలు"],
        },
        "default_sub": "Potholes and road damage",
    },
    "HEALTH": {
        "name": "Public Health Department",
        "keywords": [
            "mosquito", "mosquitoes", "fogging", "dengue", "malaria", "hospital",
            "clinic", "primary health", "phc", "medicine", "doctor", "ambulance",
            "food poisoning", "unsanitary", "epidemic", "domalu", "jwaram",
            "దోమలు", "ఆసుపత్రి", "జ్వరం", "వైద్యం",
        ],
        "subcategories": {
            "Mosquito breeding and fogging": ["mosquito", "mosquitoes", "fogging", "dengue", "malaria", "domalu", "దోమలు"],
            "Medical emergency support": ["ambulance", "emergency", "critical patient"],
            "Primary health center shortage": ["hospital", "clinic", "phc", "doctor", "medicine", "ఆసుపత్రి"],
            "Food safety inspection": ["food poisoning", "adulteration", "hotel hygiene"],
            "Unsanitary public premises": ["unsanitary", "stink", "hygiene"],
        },
        "default_sub": "Mosquito breeding and fogging",
    },
    "MUNICIPAL": {
        "name": "Municipal Corporation",
        "keywords": [
            "stray dog", "stray dogs", "stray animal", "illegal construction", "park",
            "playground", "property tax", "birth certificate", "death certificate",
            "public toilet", "municipal", "encroachment building", "community hall",
        ],
        "subcategories": {
            "Illegal construction": ["illegal construction", "unauthorized building"],
            "Stray animal menace": ["stray dog", "stray dogs", "stray animal", "dog bite"],
            "Park and playground maintenance": ["park", "playground", "bench"],
            "Civic certificate delay": ["birth certificate", "death certificate", "property tax"],
            "Public toilet maintenance": ["public toilet", "toilet", "urinal"],
        },
        "default_sub": "Park and playground maintenance",
    },
    "POLICE": {
        "name": "Police and Public Safety",
        "keywords": [
            "police", "theft", "robbery", "harassment", "assault", "safety",
            "patrol", "patrolling", "traffic signal", "noise nuisance", "loudspeaker",
            "fire", "gas leak", "crime", "accident", "cctv", "పోలీసు", "రక్షణ", "ప్రమాదం", "మంటలు",
        ],
        "subcategories": {
            "Fire or gas safety alert": ["fire", "gas leak", "flames", "cylinder", "మంటలు"],
            "Traffic signal malfunction": ["traffic signal", "signal", "traffic jam"],
            "Night patrolling request": ["patrol", "patrolling", "dark alley", "cctv"],
            "Noise nuisance": ["noise", "loudspeaker", "dj", "party noise"],
            "Public safety threat": ["police", "theft", "robbery", "harassment", "assault", "threat", "పోలీసు", "రక్షణ"],
        },
        "default_sub": "Public safety threat",
    },
    "REVENUE": {
        "name": "Revenue Department",
        "keywords": [
            "land record", "patta", "passbook", "ration card", "income certificate",
            "caste certificate", "tehsildar", "mandal office", "revenue", "relief",
            "compensation", "government land", "survey number",
        ],
        "subcategories": {
            "Land record correction": ["land record", "patta", "passbook", "survey"],
            "Certificate verification delay": ["ration card", "income certificate", "caste certificate", "tehsildar"],
            "Disaster relief disbursement": ["relief", "compensation", "crop loss"],
            "Encroachment on government land": ["government land", "revenue land"],
        },
        "default_sub": "Certificate verification delay",
    },
    "EDUCATION": {
        "name": "Education Department",
        "keywords": [
            "school", "classroom", "teacher", "mid-day meal", "midday meal",
            "scholarship", "anganwadi", "college", "textbook", "badi", "పాఠశాల",
        ],
        "subcategories": {
            "School infrastructure repair": ["school", "classroom", "bench", "roof", "badi", "పాఠశాల"],
            "Mid-day meal quality": ["mid-day meal", "midday meal", "school food"],
            "Drinking water in school": ["drinking water in school", "school water", "school toilet"],
            "Scholarship disbursement": ["scholarship", "fee reimbursement"],
        },
        "default_sub": "School infrastructure repair",
    },
    "TRANSPORT": {
        "name": "Transportation Department",
        "keywords": [
            "bus", "rtc", "bus stop", "bus shelter", "auto", "fare", "overcharging",
            "permit", "school zone", "crossing", "zebra crossing", "bassu", "బస్సు",
        ],
        "subcategories": {
            "Bus route shortage": ["bus", "rtc", "bassu", "బస్సు", "frequency"],
            "Damaged bus shelter": ["bus shelter", "bus stop"],
            "Overcharging or permit violation": ["overcharging", "fare", "permit", "auto"],
            "Unsafe school zone crossing": ["school zone", "zebra crossing", "pedestrian"],
        },
        "default_sub": "Bus route shortage",
    },
    "ENVIRONMENT": {
        "name": "Environment and Waste Management",
        "keywords": [
            "garbage", "trash", "waste", "dumping", "dustbin", "sanitation",
            "smoke", "air pollution", "plastic burning", "fallen tree", "tree branch",
            "chetha", "chetta", "చెత్త",
        ],
        "subcategories": {
            "Fallen tree blocking road": ["fallen tree", "tree branch", "uprooted tree"],
            "Illegal waste dumping": ["illegal dumping", "dumping", "waste dump"],
            "Air or smoke pollution": ["smoke", "air pollution", "plastic burning", "burning garbage"],
            "Drainage silt dumping": ["silt", "sludge"],
            "Uncollected garbage": ["garbage", "trash", "waste", "dustbin", "chetha", "chetta", "చెత్త"],
        },
        "default_sub": "Uncollected garbage",
    },
}


@dataclass(frozen=True)
class ClassificationResult:
    """Predicted civic department, subcategory, confidence, and explanation."""

    department_code: str
    department_name: str
    subcategory: str
    confidence: float
    manual_verification_required: bool
    important_keywords: list[str]
    explanation: str
    embedding_backend: str


class GrievanceClassifierService:
    """Hybrid ML + domain-rule classifier using multilingual embeddings and Scikit-learn."""

    def __init__(self, artifacts_dir: Path | None = None) -> None:
        self.artifacts_dir = artifacts_dir or settings.ml_artifacts_dir
        self._model = None
        self._label_classes: list[str] = list(DEPARTMENT_RULES.keys())
        self._model_loaded = False

    def _try_load_model(self) -> None:
        if self._model_loaded:
            return
        self._model_loaded = True
        model_path = self.artifacts_dir / "grievance_classifier.joblib"
        meta_path = self.artifacts_dir / "classifier_meta.json"
        if model_path.exists():
            try:
                self._model = joblib.load(model_path)
                if meta_path.exists():
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    self._label_classes = meta.get("classes", self._label_classes)
                logger.info("Loaded trained classifier artifact from %s", model_path)
            except Exception as exc:  # pragma: no cover
                logger.warning("Failed to load classifier artifact: %s", exc)
                self._model = None

    @staticmethod
    def _match_keywords(text_lower: str) -> tuple[dict[str, float], dict[str, list[str]]]:
        scores: dict[str, float] = {code: 0.0 for code in DEPARTMENT_RULES}
        hits: dict[str, list[str]] = {code: [] for code in DEPARTMENT_RULES}
        for code, info in DEPARTMENT_RULES.items():
            for kw in info["keywords"]:
                if " " in kw or not kw.isascii():
                    matched = kw in text_lower
                else:
                    matched = bool(re.search(rf"\b{re.escape(kw)}\b", text_lower))
                if matched:
                    # Longer multi-word phrases carry higher specificity
                    weight = 1.6 if (" " in kw or not kw.isascii()) else 1.0
                    scores[code] += weight
                    hits[code].append(kw)
        return scores, hits

    @staticmethod
    def _select_subcategory(dept_code: str, text_lower: str) -> str:
        info = DEPARTMENT_RULES[dept_code]
        best_sub = info["default_sub"]
        best_hits = 0
        for sub_name, sub_kws in info["subcategories"].items():
            count = sum(1 for kw in sub_kws if kw in text_lower)
            if count > best_hits:
                best_hits = count
                best_sub = sub_name
        return best_sub

    def classify(
        self,
        text: str,
        *,
        lang_analysis: LanguageAnalysis | None = None,
        try_transformer: bool = True,
    ) -> ClassificationResult:
        """Predict department, subcategory, confidence, and explainable routing reasons."""
        self._try_load_model()
        analysis = lang_analysis or analyze_language(text)
        combined_lower = f"{text} {analysis.normalized_text}".lower()

        rule_scores, rule_hits = self._match_keywords(combined_lower)
        total_rule = sum(rule_scores.values())
        rule_probs: dict[str, float] = {
            code: (score / total_rule if total_rule > 0 else 0.0)
            for code, score in rule_scores.items()
        }

        embedder = get_embedding_service()
        ml_probs: dict[str, float] = {}
        if self._model is not None:
            vec = embedder.encode([analysis.normalized_text], try_transformer=try_transformer)
            # Supports both embedding-based models and text-pipeline models
            try:
                probs = self._model.predict_proba(vec)[0]
            except Exception:
                probs = self._model.predict_proba([analysis.normalized_text])[0]
            classes = getattr(self._model, "classes_", self._label_classes)
            ml_probs = {str(cls): float(p) for cls, p in zip(classes, probs)}

        final_scores: dict[str, float] = {}
        for code in DEPARTMENT_RULES:
            ml_p = ml_probs.get(code, 0.0)
            r_p = rule_probs.get(code, 0.0)
            if self._model is not None:
                if total_rule > 0:
                    final_scores[code] = 0.55 * ml_p + 0.45 * r_p
                else:
                    final_scores[code] = ml_p
            else:
                final_scores[code] = r_p

        best_code = max(final_scores, key=lambda c: final_scores[c])
        best_score = final_scores[best_code]

        # Calibrate confidence cleanly in [0, 0.99]
        if total_rule == 0 and self._model is None:
            confidence = 0.25
        elif self._model is None:
            # Rule-only fallback calibration based on margin and hit strength
            hit_strength = min(rule_scores[best_code] / 2.2, 1.0)
            confidence = round(min(0.95, 0.45 + 0.45 * best_score * hit_strength), 3)
        else:
            confidence = round(min(0.99, float(best_score)), 3)

        manual_verification = confidence < settings.confidence_threshold
        dept_info = DEPARTMENT_RULES[best_code]
        subcategory = self._select_subcategory(best_code, combined_lower)
        keywords = rule_hits.get(best_code, [])[:6]
        if not keywords:
            # Extract informative content words if no exact lexicon phrase matched
            tokens = [t for t in re.findall(r"[A-Za-z\u0C00-\u0C7F]{4,}", text)][:5]
            keywords = tokens

        explanation = build_routing_explanation(
            department_name=dept_info["name"],
            subcategory=subcategory,
            confidence=confidence,
            keywords=keywords,
            detected_language=analysis.detected_language,
            is_code_mixed=analysis.is_code_mixed,
            manual_verification_required=manual_verification,
        )

        return ClassificationResult(
            department_code=best_code,
            department_name=dept_info["name"],
            subcategory=subcategory,
            confidence=confidence,
            manual_verification_required=manual_verification,
            important_keywords=keywords,
            explanation=explanation,
            embedding_backend=embedder.active_backend,
        )


_classifier_service: GrievanceClassifierService | None = None


def get_classifier_service() -> GrievanceClassifierService:
    """Return singleton GrievanceClassifierService instance."""
    global _classifier_service
    if _classifier_service is None:
        _classifier_service = GrievanceClassifierService()
    return _classifier_service

