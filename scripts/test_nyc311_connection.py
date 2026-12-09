"""Verify NYC 311 API authentication and fetch 5 sample records."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nyc311_client import NYC311APIError, NYC311Client


def main() -> int:
    env_path = PROJECT_ROOT / ".env"
    try:
        client = NYC311Client(env_path=env_path)
        result = client.verify_connection(limit=5)
    except (ValueError, NYC311APIError) as exc:
        print(f"NYC 311 API verification failed: {exc}")
        return 1

    print(f"HTTP Status Code: {result.status_code}")
    print(f"Records Returned: {result.record_count}")
    print(f"Field Names ({len(result.field_names)}):")
    print(json.dumps(result.field_names, indent=2))
    print("Sample Complaint Records:")
    print(json.dumps(result.sample_records, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

