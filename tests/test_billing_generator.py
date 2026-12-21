import json
from pathlib import Path

import pytest

from app.llm.client import LLMClientError
from app.services.billing_generator import (
    BillingGenerationError,
    generate_mock_billing,
    validate_billing_records,
)
from app.utils.file_handler import read_json_file, write_json_file
from app.validators.schemas import BillingRecord


class FakeLLMClient:
    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _make_profile(path: Path) -> Path:
    write_json_file(
        path,
        {
            "name": "Food Delivery App",
            "budget_inr_per_month": 50000,
            "description": "Food delivery platform for 10k users.",
            "tech_stack": {
                "backend": "Node.js",
                "database": "PostgreSQL",
                "storage": "Object Storage",
            },
            "non_functional_requirements": ["Scalability", "Monitoring"],
        },
    )
    return path


def _sample_records(services: list[str] | None = None) -> list[dict[str, object]]:
    service_cycle = services or [
        "Compute",
        "Compute",
        "Compute",
        "Database",
        "Database",
        "Storage",
        "Storage",
        "Networking",
        "Networking",
        "Monitoring",
        "Monitoring",
        "Compute",
    ]
    records: list[dict[str, object]] = []
    for index, service in enumerate(service_cycle, start=1):
        records.append(
            {
                "month": "2025-01",
                "service": service,
                "resource_id": f"res-{index:02d}",
                "region": "ap-south-1",
                "usage_type": "on-demand",
                "usage_quantity": 100.0 + index,
                "unit": "hours",
                "cost_inr": 2500.0,
                "desc": f"{service} resource {index}",
            }
        )
    return records


def test_generate_mock_billing_writes_valid_records(tmp_path: Path) -> None:
    profile_path = _make_profile(tmp_path / "project_profile.json")
    billing_path = tmp_path / "mock_billing.json"
    expected = _sample_records()
    client = FakeLLMClient([json.dumps(expected)])

    records = generate_mock_billing(profile_path, billing_path, client=client)

    assert len(records) == 12
    assert all(isinstance(item, BillingRecord) for item in records)
    assert read_json_file(billing_path) == expected


def test_validate_billing_records_accepts_cloud_specific_names() -> None:
    records = _sample_records(
        [
            "EC2",
            "EC2",
            "Lambda",
            "RDS",
            "RDS",
            "S3",
            "S3",
            "Load Balancer",
            "CloudFront",
            "CloudWatch",
            "CloudWatch",
            "EC2",
        ]
    )
    validated = validate_billing_records(records)
    assert len(validated) == 12


def test_generate_mock_billing_unwraps_single_key_dict(tmp_path: Path) -> None:
    profile_path = _make_profile(tmp_path / "project_profile.json")
    billing_path = tmp_path / "mock_billing.json"
    expected = _sample_records()
    client = FakeLLMClient([json.dumps({"records": expected})])

    records = generate_mock_billing(profile_path, billing_path, client=client)
    assert len(records) == 12


def test_generate_mock_billing_retries_when_category_missing(tmp_path: Path) -> None:
    profile_path = _make_profile(tmp_path / "project_profile.json")
    billing_path = tmp_path / "mock_billing.json"
    incomplete = _sample_records(["Compute"] * 12)
    complete = _sample_records()
    client = FakeLLMClient([json.dumps(incomplete), json.dumps(complete)])

    records = generate_mock_billing(profile_path, billing_path, client=client)

    assert len(records) == 12
    assert len(client.calls) == 2


def test_validate_billing_records_rejects_out_of_range_count() -> None:
    too_few = _sample_records()[:11]
    with pytest.raises(ValueError, match="12 to 20"):
        validate_billing_records(too_few)

    too_many = _sample_records() + _sample_records()[:9]
    with pytest.raises(ValueError, match="12 to 20"):
        validate_billing_records(too_many)


def test_generate_mock_billing_fails_on_missing_profile(tmp_path: Path) -> None:
    with pytest.raises(BillingGenerationError):
        generate_mock_billing(
            tmp_path / "missing_profile.json",
            tmp_path / "mock_billing.json",
            client=FakeLLMClient([]),
        )


def test_generate_mock_billing_fails_gracefully_on_bad_llm_output(tmp_path: Path) -> None:
    profile_path = _make_profile(tmp_path / "project_profile.json")
    billing_path = tmp_path / "mock_billing.json"
    client = FakeLLMClient(
        [
            "not json",
            json.dumps(_sample_records()[:11]),
            json.dumps(_sample_records(["Compute"] * 12)),
        ]
    )

    with pytest.raises(BillingGenerationError):
        generate_mock_billing(profile_path, billing_path, client=client)

    assert len(client.calls) == 3
    assert not billing_path.exists()


def test_generate_mock_billing_propagates_client_error(tmp_path: Path) -> None:
    profile_path = _make_profile(tmp_path / "project_profile.json")
    billing_path = tmp_path / "mock_billing.json"
    client = FakeLLMClient([LLMClientError("HTTP 503 unavailable")])

    with pytest.raises(BillingGenerationError, match="HTTP 503"):
        generate_mock_billing(profile_path, billing_path, client=client)
