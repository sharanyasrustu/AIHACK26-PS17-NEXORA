"""NYC 311 Open Data (Socrata) API client for PS-17 grievance ingestion."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import requests
from dotenv import load_dotenv

DEFAULT_BASE_URL = "https://data.cityofnewyork.us/resource"
DEFAULT_DATASET_ID = "erm2-nwe9"
ENV_TOKEN_KEY = "NYC_311_APP_TOKEN"

logger = logging.getLogger(__name__)


class NYC311APIError(RuntimeError):
    """Raised when the NYC 311 API returns an error or cannot be reached."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class ConnectionCheckResult:
    """Result of verifying the NYC 311 API connection with a small sample fetch."""

    status_code: int
    record_count: int
    field_names: list[str]
    sample_records: list[dict[str, Any]]


def load_app_token(env_path: str | Path | None = None) -> str:
    """Load NYC_311_APP_TOKEN from the environment or a .env file without logging it."""
    if env_path is not None:
        load_dotenv(dotenv_path=Path(env_path), override=False)
    else:
        load_dotenv(override=False)

    token = os.getenv(ENV_TOKEN_KEY, "").strip()
    if not token:
        raise ValueError(
            f"{ENV_TOKEN_KEY} is not set. Add it to your .env file or environment variables."
        )
    return token


def _extract_field_names(records: list[dict[str, Any]]) -> list[str]:
    """Return ordered unique field names across a list of Socrata records."""
    fields: list[str] = []
    seen: set[str] = set()
    for record in records:
        for key in record.keys():
            if key not in seen:
                seen.add(key)
                fields.append(key)
    return fields


def normalize_grievance(record: dict[str, Any]) -> dict[str, Any]:
    """Extract canonical PS-17 classification and routing fields from a 311 record."""
    return {
        "unique_key": record.get("unique_key"),
        "created_date": record.get("created_date"),
        "complaint_type": record.get("complaint_type"),
        "descriptor": record.get("descriptor"),
        "agency": record.get("agency"),
        "agency_name": record.get("agency_name"),
        "location_type": record.get("location_type"),
        "incident_zip": record.get("incident_zip"),
        "incident_address": record.get("incident_address"),
        "street_name": record.get("street_name"),
        "city": record.get("city"),
        "borough": record.get("borough"),
        "status": record.get("status"),
        "open_data_channel_type": record.get("open_data_channel_type"),
        "latitude": record.get("latitude"),
        "longitude": record.get("longitude"),
    }


class NYC311Client:
    """Client for querying NYC 311 Service Requests (dataset erm2-nwe9) via Socrata."""

    def __init__(
        self,
        app_token: str | None = None,
        *,
        dataset_id: str = DEFAULT_DATASET_ID,
        base_url: str = DEFAULT_BASE_URL,
        env_path: str | Path | None = None,
        timeout: int = 30,
        max_retries: int = 2,
        session: requests.Session | None = None,
    ) -> None:
        token = app_token.strip() if app_token is not None else load_app_token(env_path)
        if not token:
            raise ValueError(f"{ENV_TOKEN_KEY} must not be empty.")

        self._app_token = token
        self.dataset_id = dataset_id
        self.endpoint = f"{base_url.rstrip('/')}/{dataset_id}.json"
        self.timeout = timeout
        self.max_retries = max_retries
        self._session = session or requests.Session()
        self._session.headers.update({"Accept": "application/json"})

    def __repr__(self) -> str:
        return f"NYC311Client(dataset_id={self.dataset_id!r}, endpoint={self.endpoint!r})"

    def _build_params(
        self,
        *,
        limit: int,
        offset: int = 0,
        where: str | None = None,
        select: list[str] | None = None,
        order: str | None = "created_date DESC",
    ) -> dict[str, Any]:
        if limit <= 0:
            raise ValueError("limit must be a positive integer.")
        if offset < 0:
            raise ValueError("offset must be non-negative.")

        params: dict[str, Any] = {"$limit": limit, "$offset": offset}
        if where:
            params["$where"] = where
        if select:
            params["$select"] = ", ".join(select)
        if order:
            params["$order"] = order
        return params

    def _request_json(self, params: dict[str, Any]) -> tuple[int, list[dict[str, Any]]]:
        """Execute a GET request with X-App-Token auth and basic retry on 429/5xx."""
        headers = {"X-App-Token": self._app_token}
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = self._session.get(
                    self.endpoint,
                    headers=headers,
                    params=params,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise NYC311APIError(
                    f"Network error contacting NYC 311 API: {type(exc).__name__}"
                ) from exc

            if response.status_code == 200:
                payload = response.json()
                if not isinstance(payload, list):
                    raise NYC311APIError(
                        "Unexpected API response format: expected a JSON array.",
                        status_code=response.status_code,
                    )
                return response.status_code, payload

            if response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                time.sleep(0.5 * (attempt + 1))
                continue

            raise self._build_http_error(response)

        raise NYC311APIError(f"NYC 311 API request failed: {type(last_error).__name__}")

    @staticmethod
    def _build_http_error(response: requests.Response) -> NYC311APIError:
        snippet = response.text[:300].strip()
        if response.status_code in (401, 403):
            return NYC311APIError(
                f"Authentication failed (HTTP {response.status_code}). "
                f"Verify NYC_311_APP_TOKEN in .env. Server message: {snippet}",
                status_code=response.status_code,
            )
        return NYC311APIError(
            f"NYC 311 API request failed with HTTP {response.status_code}: {snippet}",
            status_code=response.status_code,
        )

    def verify_connection(self, limit: int = 5) -> ConnectionCheckResult:
        """Verify authentication and connectivity by fetching a small sample of records."""
        params = self._build_params(limit=limit, offset=0, order="created_date DESC")
        status_code, records = self._request_json(params)
        logger.info("NYC 311 API check succeeded with HTTP %s (%s records)", status_code, len(records))
        return ConnectionCheckResult(
            status_code=status_code,
            record_count=len(records),
            field_names=_extract_field_names(records),
            sample_records=records,
        )

    def fetch_records(
        self,
        *,
        limit: int = 1000,
        offset: int = 0,
        where: str | None = None,
        select: list[str] | None = None,
        order: str | None = "created_date DESC",
    ) -> list[dict[str, Any]]:
        """Fetch a single page of NYC 311 records."""
        params = self._build_params(
            limit=limit,
            offset=offset,
            where=where,
            select=select,
            order=order,
        )
        _, records = self._request_json(params)
        return records

    def iter_records(
        self,
        *,
        total_limit: int,
        batch_size: int = 1000,
        where: str | None = None,
        select: list[str] | None = None,
        order: str | None = "created_date DESC, unique_key DESC",
    ) -> Iterator[dict[str, Any]]:
        """Yield up to total_limit records using Socrata $limit/$offset pagination."""
        if total_limit <= 0:
            raise ValueError("total_limit must be a positive integer.")
        if batch_size <= 0:
            raise ValueError("batch_size must be a positive integer.")

        fetched = 0
        offset = 0
        while fetched < total_limit:
            page_limit = min(batch_size, total_limit - fetched)
            batch = self.fetch_records(
                limit=page_limit,
                offset=offset,
                where=where,
                select=select,
                order=order,
            )
            if not batch:
                break
            for record in batch:
                yield record
            fetched += len(batch)
            if len(batch) < page_limit:
                break
            offset += len(batch)

