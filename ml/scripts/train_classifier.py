"""Train and evaluate the VYORA AI civic grievance classifier and duplicate detector."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.embedding_service import get_embedding_service

PROCESSED_DIR = PROJECT_ROOT / "ml" / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _compute_cls_metrics(y_true: list[str], y_pred: list[str]) -> dict:
    return {
        "support": len(y_true),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_macro": round(
            float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
        "recall_macro": round(
            float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
        "macro_f1": round(
            float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
    }


def _evaluate_duplicates(dup_rows: list[dict], embedder, threshold: float = 0.62) -> dict:
    if not dup_rows:
        return {"support": 0}
    vecs_a = embedder.encode([r["norm_a"] for r in dup_rows])
    vecs_b = embedder.encode([r["norm_b"] for r in dup_rows])
    sims = np.sum(vecs_a * vecs_b, axis=1)

    y_true = [int(r["is_duplicate"]) for r in dup_rows]
    y_pred = [1 if float(s) >= threshold else 0 for s in sims]

    return {
        "support": len(y_true),
        "threshold": threshold,
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
    }


def _evaluate_cfpb_transfer(cfpb_rows: list[dict], embedder) -> dict:
    if len(cfpb_rows) < 50:
        return {"status": "skipped"}
    texts = [r["text"] for r in cfpb_rows]
    labels = [r["label"] for r in cfpb_rows]
    # Keep labels with at least 10 samples for stratified split
    from collections import Counter

    counts = Counter(labels)
    valid = [(t, l) for t, l in zip(texts, labels) if counts[l] >= 10]
    if len(valid) < 40:
        return {"status": "skipped_insufficient_classes"}

    v_texts, v_labels = zip(*valid)
    x_tr, x_te, y_tr, y_te = train_test_split(
        list(v_texts), list(v_labels), test_size=0.25, random_state=42, stratify=list(v_labels)
    )
    emb_tr = embedder.encode(x_tr)
    emb_te = embedder.encode(x_te)
    clf = LogisticRegression(max_iter=500, class_weight="balanced")
    clf.fit(emb_tr, y_tr)
    preds = clf.predict(emb_te)
    return _compute_cls_metrics(list(y_te), list(preds))


def main() -> int:
    train_rows = _read_jsonl(PROCESSED_DIR / "train.jsonl")
    val_rows = _read_jsonl(PROCESSED_DIR / "val.jsonl")
    test_rows = _read_jsonl(PROCESSED_DIR / "test.jsonl")
    multi_rows = _read_jsonl(PROCESSED_DIR / "multilingual_test.jsonl")
    dup_rows = _read_jsonl(PROCESSED_DIR / "duplicate_eval_pairs.jsonl")
    cfpb_rows = _read_jsonl(PROCESSED_DIR / "cfpb_transfer_sample.jsonl")

    if not train_rows or not test_rows:
        raise RuntimeError("Run ml/scripts/prepare_datasets.py before training.")

    embedder = get_embedding_service()
    x_train = embedder.encode([r["normalized_text"] for r in train_rows])
    y_train = [r["label"] for r in train_rows]

    clf = LogisticRegression(
        max_iter=1000,
        C=2.5,
        class_weight="balanced",
        random_state=42,
    )
    clf.fit(x_train, y_train)

    x_test = embedder.encode([r["normalized_text"] for r in test_rows])
    y_test = [r["label"] for r in test_rows]
    test_preds = list(clf.predict(x_test))
    classifier_metrics = _compute_cls_metrics(y_test, test_preds)

    if val_rows:
        x_val = embedder.encode([r["normalized_text"] for r in val_rows])
        y_val = [r["label"] for r in val_rows]
        val_preds = list(clf.predict(x_val))
        classifier_metrics["validation"] = _compute_cls_metrics(y_val, val_preds)

    multilingual_eval: dict = {}
    if multi_rows:
        x_multi = embedder.encode([r["normalized_text"] for r in multi_rows])
        y_multi = [r["label"] for r in multi_rows]
        multi_preds = list(clf.predict(x_multi))
        multilingual_eval["overall"] = _compute_cls_metrics(y_multi, multi_preds)

        for tag in ("en", "te", "te-en", "noisy"):
            idxs = [i for i, r in enumerate(multi_rows) if r.get("language_tag") == tag]
            if idxs:
                multilingual_eval[tag] = _compute_cls_metrics(
                    [y_multi[i] for i in idxs],
                    [multi_preds[i] for i in idxs],
                )

    duplicate_metrics = _evaluate_duplicates(dup_rows, embedder)
    cfpb_transfer_metrics = _evaluate_cfpb_transfer(cfpb_rows, embedder)

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, ARTIFACTS_DIR / "grievance_classifier.joblib")
    (ARTIFACTS_DIR / "classifier_meta.json").write_text(
        json.dumps(
            {
                "classes": [str(c) for c in clf.classes_],
                "embedding_backend": embedder.active_backend,
                "train_samples": len(train_rows),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    metrics_payload = {
        "embedding_backend": embedder.active_backend,
        "classifier_metrics": classifier_metrics,
        "multilingual_eval": multilingual_eval,
        "duplicate_metrics": duplicate_metrics,
        "cfpb_transfer_experiment": cfpb_transfer_metrics,
    }
    (ARTIFACTS_DIR / "metrics.json").write_text(
        json.dumps(metrics_payload, indent=2),
        encoding="utf-8",
    )

    print("Training & Evaluation Complete:")
    print(json.dumps(metrics_payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

