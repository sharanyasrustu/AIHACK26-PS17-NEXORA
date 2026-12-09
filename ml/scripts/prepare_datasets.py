"""Prepare leak-free train/val/test datasets from NYC 311, multilingual corpus, and CFPB transfer sample."""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.language_service import analyze_language
from ml.data.taxonomy_mapping import (
    MULTILINGUAL_CIVIC_CORPUS,
    map_nyc311_record_to_department,
    nyc311_record_to_text,
)

RAW_DIR = PROJECT_ROOT / "ml" / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "ml" / "data" / "processed"

# Documented duplicate evaluation pairs: (text_a, text_b, is_duplicate)
DUPLICATE_EVAL_PAIRS: list[tuple[str, str, int]] = [
    ("Water leakage near the main road.", "Maa street main road daggara water pipe leak avutundi.", 1),
    ("Water leakage near the main road.", "There is a pipeline leakage near the main road.", 1),
    ("There is no drinking water supply in our street for three days.", "మా వీధిలో మూడు రోజులుగా తాగునీరు రావడం లేదు.", 1),
    ("Street lights are not working in our locality.", "Street lights work avvatledu, night time lo chala problem avutundi.", 1),
    ("Garbage has not been collected from our colony for 5 days.", "Maa street lo chetha collect cheyyatledu five days nunchi.", 1),
    ("Large potholes on main road causing traffic accidents.", "Maa colony road motham gunthalu padindi.", 1),
    ("Transformer sparking and power outage in ward 4.", "Frequent power outages due to transformer issue in ward 4.", 1),
    ("Water leakage near the main road.", "Street lights are not working in our locality.", 0),
    ("Garbage has not been collected from our colony.", "Damaged electric pole leaning near school gate.", 0),
    ("There is no drinking water supply in our street.", "Government school roof leaking during rain.", 0),
    ("Large potholes on main road causing accidents.", "Primary health center lacks fever medicines.", 0),
    ("Stray dog menace near residential park.", "Mandal revenue office ration card delay.", 0),
]


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _prepare_cfpb_transfer_sample(max_rows: int = 1500) -> list[dict]:
    """Extract a clean sample from complaints.csv for transferable text-classification experiments."""
    csv_path = PROJECT_ROOT / "complaints.csv"
    if not csv_path.exists() or not csv_path.is_file():
        return []

    rows: list[dict] = []
    with csv_path.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
        reader = csv.DictReader(fh)
        for idx, rec in enumerate(reader):
            if idx >= 12000 or len(rows) >= max_rows:
                break
            product = (rec.get("Product") or "").strip()
            issue = (rec.get("Issue") or "").strip()
            sub_issue = (rec.get("Sub-issue") or "").strip()
            if not product or not issue:
                continue
            text = f"{issue}. {sub_issue}".strip(". ")
            rows.append({"text": text, "label": product, "source": "cfpb_transfer"})
    return rows


def main() -> int:
    rng = random.Random(42)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    train_rows: list[dict] = []
    val_rows: list[dict] = []
    test_rows: list[dict] = []
    multilingual_test_rows: list[dict] = []

    seen_texts: set[str] = set()

    # 1. Load multilingual civic corpus (explicit leak-free split hints)
    for text, dept_code, lang_tag, split_hint in MULTILINGUAL_CIVIC_CORPUS:
        norm = analyze_language(text).normalized_text
        key = text.strip().lower()
        if key in seen_texts:
            continue
        seen_texts.add(key)
        item = {
            "text": text,
            "normalized_text": norm,
            "label": dept_code,
            "language_tag": lang_tag,
            "source": "synthetic_multilingual",
        }
        if split_hint == "train":
            train_rows.append(item)
        elif split_hint == "val":
            val_rows.append(item)
        else:
            test_rows.append(item)
            multilingual_test_rows.append(item)

    # 2. Load NYC 311 sample (if fetched) and adapt to civic taxonomy without text overlap
    nyc_path = RAW_DIR / "nyc311_sample.json"
    nyc_rows: list[dict] = []
    if nyc_path.exists():
        raw_nyc = json.loads(nyc_path.read_text(encoding="utf-8"))
        per_dept_counts: Counter[str] = Counter()
        for rec in raw_nyc:
            dept = map_nyc311_record_to_department(rec)
            if dept is None or per_dept_counts[dept] >= 120:
                continue
            raw_text = nyc311_record_to_text(rec)
            if not raw_text:
                continue
            key = raw_text.lower()
            # Keep unique descriptions per split to avoid duplicate leakage across train/test
            if key in seen_texts:
                continue
            seen_texts.add(key)
            per_dept_counts[dept] += 1
            nyc_rows.append(
                {
                    "text": raw_text,
                    "normalized_text": analyze_language(raw_text).normalized_text,
                    "label": dept,
                    "language_tag": "en",
                    "source": "nyc311_adapted",
                }
            )

        rng.shuffle(nyc_rows)
        n_total = len(nyc_rows)
        n_train = int(0.7 * n_total)
        n_val = int(0.15 * n_total)
        train_rows.extend(nyc_rows[:n_train])
        val_rows.extend(nyc_rows[n_train : n_train + n_val])
        test_rows.extend(nyc_rows[n_train + n_val :])

    # 3. Duplicate evaluation pairs
    dup_rows = [
        {
            "text_a": a,
            "text_b": b,
            "norm_a": analyze_language(a).normalized_text,
            "norm_b": analyze_language(b).normalized_text,
            "is_duplicate": lbl,
        }
        for a, b, lbl in DUPLICATE_EVAL_PAIRS
    ]

    # 4. CFPB transferable text-classification sample
    cfpb_rows = _prepare_cfpb_transfer_sample()

    _write_jsonl(PROCESSED_DIR / "train.jsonl", train_rows)
    _write_jsonl(PROCESSED_DIR / "val.jsonl", val_rows)
    _write_jsonl(PROCESSED_DIR / "test.jsonl", test_rows)
    _write_jsonl(PROCESSED_DIR / "multilingual_test.jsonl", multilingual_test_rows)
    _write_jsonl(PROCESSED_DIR / "duplicate_eval_pairs.jsonl", dup_rows)
    if cfpb_rows:
        _write_jsonl(PROCESSED_DIR / "cfpb_transfer_sample.jsonl", cfpb_rows)

    print(
        f"Prepared datasets -> train: {len(train_rows)}, val: {len(val_rows)}, "
        f"test: {len(test_rows)}, multilingual_test: {len(multilingual_test_rows)}, "
        f"dup_pairs: {len(dup_rows)}, cfpb_transfer: {len(cfpb_rows)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

