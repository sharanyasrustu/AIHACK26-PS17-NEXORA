"""Fetch a controlled sample of NYC 311 records (erm2-nwe9) for dataset preparation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nyc311_client import NYC311Client


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch a controlled NYC 311 training sample.")
    parser.add_argument("--limit", type=int, default=2500, help="Number of records to fetch (default: 2500)")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "ml" / "data" / "raw" / "nyc311_sample.json",
    )
    args = parser.parse_args()

    client = NYC311Client(env_path=PROJECT_ROOT / ".env")
    records = list(
        client.iter_records(
            total_limit=args.limit,
            batch_size=min(500, args.limit),
            order="created_date DESC",
            select=[
                "unique_key",
                "created_date",
                "agency",
                "agency_name",
                "complaint_type",
                "descriptor",
                "location_type",
                "incident_zip",
                "borough",
                "status",
                "latitude",
                "longitude",
            ],
        )
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"Saved {len(records)} NYC 311 records to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

