"""Unit tests for the NYC 311 API client."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from src.nyc311_client import (
    NYC311APIError,
    NYC311Client,
    load_app_token,
    normalize_grievance,
)


def _mock_response(status_code: int, json_data=None, text: str = "") -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.text = text
    return resp


def test_load_app_token_reads_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("NYC_311_APP_TOKEN", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("NYC_311_APP_TOKEN=dummy-test-token\n", encoding="utf-8")

    assert load_app_token(env_file) == "dummy-test-token"


def test_load_app_token_raises_when_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("NYC_311_APP_TOKEN", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="NYC_311_APP_TOKEN"):
        load_app_token(env_file)


def test_verify_connection_sends_token_header_and_parses_fields():
    sample = [
        {"unique_key": "1", "complaint_type": "Noise - Residential", "agency": "NYPD"},
        {"unique_key": "2", "complaint_type": "HEAT/HOT WATER", "borough": "BRONX"},
    ]
    session = MagicMock(spec=requests.Session)
    session.headers = {}
    session.get.return_value = _mock_response(200, sample)

    client = NYC311Client(app_token="secret-token-value", session=session)
    result = client.verify_connection(limit=5)

    assert result.status_code == 200
    assert result.record_count == 2
    assert result.field_names == ["unique_key", "complaint_type", "agency", "borough"]
    assert result.sample_records == sample

    call_kwargs = session.get.call_args.kwargs
    assert call_kwargs["headers"]["X-App-Token"] == "secret-token-value"
    assert call_kwargs["params"]["$limit"] == 5
    assert "secret-token-value" not in repr(client)


def test_auth_error_does_not_leak_token():
    session = MagicMock(spec=requests.Session)
    session.headers = {}
    session.get.return_value = _mock_response(403, text='{"message":"Invalid app_token"}')

    client = NYC311Client(app_token="super-secret-token", session=session, max_retries=0)
    with pytest.raises(NYC311APIError) as exc_info:
        client.verify_connection(limit=5)

    assert exc_info.value.status_code == 403
    assert "super-secret-token" not in str(exc_info.value)


def test_iter_records_paginates_until_total_limit():
    session = MagicMock(spec=requests.Session)
    session.headers = {}
    session.get.side_effect = [
        _mock_response(200, [{"unique_key": "1"}, {"unique_key": "2"}]),
        _mock_response(200, [{"unique_key": "3"}]),
    ]

    client = NYC311Client(app_token="test-token", session=session)
    records = list(client.iter_records(total_limit=3, batch_size=2))

    assert [r["unique_key"] for r in records] == ["1", "2", "3"]
    assert session.get.call_count == 2
    assert session.get.call_args_list[0].kwargs["params"]["$offset"] == 0
    assert session.get.call_args_list[1].kwargs["params"]["$offset"] == 2


def test_normalize_grievance_maps_expected_fields():
    raw = {
        "unique_key": "71368527",
        "created_date": "2026-12-06T02:06:12.000",
        "agency": "NYPD",
        "agency_name": "New York City Police Department",
        "complaint_type": "Noise - Residential",
        "descriptor": "Banging/Pounding",
        "borough": "BROOKLYN",
        "incident_zip": "11201",
    }
    normalized = normalize_grievance(raw)

    assert normalized["unique_key"] == "71368527"
    assert normalized["agency"] == "NYPD"
    assert normalized["complaint_type"] == "Noise - Residential"
    assert normalized["borough"] == "BROOKLYN"
    assert normalized["latitude"] is None

