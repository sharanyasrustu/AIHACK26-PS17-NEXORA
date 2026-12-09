"""Multilingual & code-mixed (English / Telugu / Tanglish) text analysis and TTS segmentation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TELUGU_SCRIPT_RE = re.compile(r"[\u0C00-\u0C7F]+")
OTHER_INDIC_OR_NON_LATIN_RE = re.compile(
    r"[\u0900-\u097F\u0980-\u09FF\u0A00-\u0A7F\u0A80-\u0AFF\u0B00-\u0B7F\u0B80-\u0BFF\u0C80-\u0CFF\u0D00-\u0D7F]"
)
ASCII_WORD_RE = re.compile(r"[A-Za-z]+")

# Romanized Telugu (Tanglish) markers and civic vocabulary bridged to English semantics
TANGLISH_LEXICON: dict[str, str] = {
    "maa": "our",
    "maaku": "to us",
    "memu": "we",
    "na": "my",
    "naa": "my",
    "enti": "what",
    "yenti": "what",
    "cheppu": "tell",
    "cheppandi": "please tell",
    "veedhi": "street",
    "veedhilo": "in street",
    "veedilo": "in street",
    "daggara": "near",
    "nunchi": "since",
    "roju": "day",
    "rojulu": "days",
    "rojuluga": "for days",
    "neeru": "water",
    "neellu": "water",
    "taguneeru": "drinking water",
    "thaguneeru": "drinking water",
    "ledu": "not available",
    "raavadam": "coming",
    "ravadam": "coming",
    "avutundi": "happening",
    "avuthundi": "happening",
    "avvatledu": "not working",
    "cheyyandi": "please do",
    "cheyandi": "please do",
    "cheyyali": "want to do",
    "cheyali": "want to do",
    "chala": "very",
    "samasya": "problem",
    "kaluva": "drainage",
    "muri": "sewage",
    "chetha": "garbage",
    "chetta": "garbage",
    "guntha": "pothole",
    "gunthalu": "potholes",
    "rodd": "road",
    "karent": "electricity",
    "velugutaledu": "not glowing",
    "pagilindi": "broken",
    "padindi": "fallen",
    "leek": "leak",
    "kaalutundi": "burning",
    "mantalu": "fire",
    "bhayam": "danger",
    "pramadam": "danger",
    "domalu": "mosquitoes",
    "jwaram": "fever",
    "badi": "school",
    "bassu": "bus",
    "ekkuva": "more",
    "ayyaya": "happened",
    "ayyayi": "happened",
    "enni": "how many",
    "gatha": "past",
    "nelallo": "in months",
    "mari": "then",
    "inka": "still",
    "enduku": "why",
    "unnai": "are there",
    "unnayi": "are there",
    "undhi": "is there",
    "undi": "is there",
    "kavali": "needed",
    "motham": "entire",
    "vachindi": "came",
    "vastundi": "coming",
}

# Key Telugu script civic & query roots bridged to English semantic cues
TELUGU_CIVIC_BRIDGE: dict[str, str] = {
    "నీరు": "water",
    "తాగునీరు": "drinking water",
    "డ్రైనేజీ": "drainage",
    "కాలువ": "drainage",
    "పైప్": "pipeline",
    "కరెంట్": "electricity",
    "విద్యుత్": "electricity",
    "వీధి దీపాలు": "street lights",
    "ట్రాన్స్‌ఫార్మర్": "transformer",
    "స్తంభం": "electric pole",
    "రోడ్డు": "road",
    "గుంతలు": "potholes",
    "చెత్త": "garbage",
    "దోమలు": "mosquitoes",
    "ఆసుపత్రి": "hospital",
    "పాఠశాల": "school",
    "బస్సు": "bus",
    "పోలీసు": "police",
    "రక్షణ": "safety",
    "ప్రమాదం": "danger",
    "మంటలు": "fire",
    "ఆలస్యం": "delay",
    "ఎందుకు": "why",
    "ఫిర్యాదు": "complaint",
    "ఎన్ని": "how many",
    "నెలల్లో": "months",
    "నెలల": "months",
    "గత": "last",
    "ఐదు": "five",
    "ఆరు": "six",
    "మూడు": "three",
    "నాలుగు": "four",
    "రెండు": "two",
    "చెప్పండి": "tell",
    "ఏంటి": "what",
    "పెండింగ్": "pending",
    "పరిష్కారం": "resolved",
    "నివేదిక": "report",
}


@dataclass(frozen=True)
class LanguageAnalysis:
    """Detected language profile, confidence, and non-destructive semantic normalization."""

    detected_language: str  # en | te | te-en | te-translit | other | unclear
    response_language: str  # en | te | te-en
    is_code_mixed: bool
    confidence: float
    needs_clarification: bool
    normalized_text: str
    matched_tanglish_terms: list[str] = field(default_factory=list)


def analyze_language(text: str) -> LanguageAnalysis:
    """Detect English, Telugu, Telugu-English code-mixed, or transliterated Telugu accurately."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) < 2:
        return LanguageAnalysis(
            detected_language="unclear",
            response_language="en",
            is_code_mixed=False,
            confidence=0.2,
            needs_clarification=True,
            normalized_text=cleaned,
        )

    # Guard: do not silently assume non-Telugu Indian scripts (e.g. Hindi/Tamil/Kannada) are Telugu
    has_other_script = bool(OTHER_INDIC_OR_NON_LATIN_RE.search(cleaned))
    telugu_chunks = TELUGU_SCRIPT_RE.findall(cleaned)
    has_telugu_script = len(telugu_chunks) > 0
    ascii_words = [w.lower() for w in ASCII_WORD_RE.findall(cleaned)]

    if has_other_script and not has_telugu_script:
        return LanguageAnalysis(
            detected_language="other",
            response_language="en",
            is_code_mixed=False,
            confidence=0.35,
            needs_clarification=True,
            normalized_text=cleaned,
        )

    tanglish_hits = [w for w in ascii_words if w in TANGLISH_LEXICON]
    # Filter trivial short stop/ID fragments when checking English vs Tanglish
    meaningful_english = [
        w for w in ascii_words if w not in TANGLISH_LEXICON and len(w) >= 2 and w not in ("lo", "ki", "ni", "vy")
    ]

    if has_telugu_script and len(meaningful_english) >= 1:
        detected_language = "te-en"
        response_language = "te"
        is_code_mixed = True
        confidence = 0.94
    elif has_telugu_script:
        detected_language = "te"
        response_language = "te"
        is_code_mixed = False
        confidence = 0.97
    elif tanglish_hits:
        # Distinguish predominantly transliterated Telugu vs balanced Tanglish code-mix
        ratio = len(tanglish_hits) / max(len(ascii_words), 1)
        if ratio >= 0.45 or (len(tanglish_hits) >= 3 and len(meaningful_english) <= 3):
            detected_language = "te-translit"
        else:
            detected_language = "te-en"
        response_language = "te"
        is_code_mixed = True
        confidence = 0.88
    elif ascii_words:
        detected_language = "en"
        response_language = "en"
        is_code_mixed = False
        confidence = 0.95 if len(ascii_words) >= 2 else 0.72
    else:
        return LanguageAnalysis(
            detected_language="unclear",
            response_language="en",
            is_code_mixed=False,
            confidence=0.25,
            needs_clarification=True,
            normalized_text=cleaned,
        )

    bridged_tokens: list[str] = []
    for token in tanglish_hits:
        mapped = TANGLISH_LEXICON[token]
        if mapped not in bridged_tokens:
            bridged_tokens.append(mapped)
    for te_term, en_term in TELUGU_CIVIC_BRIDGE.items():
        if te_term in cleaned and en_term not in bridged_tokens:
            bridged_tokens.append(en_term)

    normalized = cleaned
    if bridged_tokens:
        normalized = f"{cleaned} [semantic_bridge: {' '.join(bridged_tokens)}]"

    return LanguageAnalysis(
        detected_language=detected_language,
        response_language=response_language,
        is_code_mixed=is_code_mixed,
        confidence=confidence,
        needs_clarification=confidence < 0.45,
        normalized_text=normalized,
        matched_tanglish_terms=list(dict.fromkeys(tanglish_hits)),
    )


def build_single_language_tts_segments(text: str, response_language: str) -> list[dict[str, str]]:
    """Return single-language TTS segments (strictly Telugu or strictly English, no mixed voice)."""
    clean = re.sub(r"[*_`#]+", "", text).strip()
    if not clean:
        return []
    lang = "te" if response_language in ("te", "te-en", "te-translit") else "en"
    bcp47 = "te-IN" if lang == "te" else "en-IN"
    return [{"text": clean, "language": lang, "bcp47_lang": bcp47}]
