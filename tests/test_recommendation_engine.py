import json
from pathlib import Path

import pytest

from app.llm.client import LLMClientError
from app.services.recommendation_engine import (
    RecommendationError,
    generate_cost_optimization_report,
    validate_recommendations,
)
from app.utils.file_handler import read_json_file, write_json_file
from app.validators.schemas import CostOptimizationReport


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


def _seed_inputs(tmp_path: Path) -> tuple[Path, Path]:
    profile_path = tmp_path / "project_profile.json"
    billing_path = tmp_path / "mock_billing.json"

    write_json_file(
        profile_path,
        {
            "name": "Ecommerce Market Analysis Tool",
            "budget_inr_per_month": 3000,
            "description": "Tracks top-selling products monthly.",
            "tech_stack": {"frontend": "React", "backend": "Node.js", "database": "MongoDB"},
            "non_functional_requirements": ["Cost efficiency"],
        },
    )
    records = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"res-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 100,
            "unit": "hours",
            "cost_inr": cost,
            "desc": f"{service} resource {idx}",
        }
        for idx, (service, cost) in enumerate(
            [
                ("Compute", 1200.0),
                ("Compute", 450.0),
                ("Database", 900.0),
                ("Storage", 350.0),
                ("Networking", 650.0),
                ("Networking", 300.0),
                ("Monitoring", 200.0),
                ("Compute", 100.0),
                ("Database", 150.0),
                ("Storage", 100.0),
                ("Networking", 50.0),
                ("Monitoring", 50.0),
            ],
            start=1,
        )
    ]
    write_json_file(billing_path, records)
    return profile_path, billing_path


def _sample_recommendations(count: int = 6) -> list[dict[str, object]]:
    types = [
        "right_sizing",
        "free_tier",
        "open_source",
        "optimization",
        "alternative_provider",
        "architecture",
        "optimization",
    ]
    items: list[dict[str, object]] = []
    for idx in range(count):
        items.append(
            {
                "title": f"Optimization {idx + 1}",
                "service": "Compute" if idx % 2 == 0 else "Database",
                "current_cost": 1000.0,
                "potential_savings": 400.0,
                "recommendation_type": types[idx % len(types)],
                "description": "Reduce cloud spend without impacting reliability.",
                "implementation_effort": "low",
                "risk_level": "low",
                "steps": ["Audit usage", "Apply change", "Verify metrics"],
                "cloud_providers": ["AWS", "Azure", "GCP"],
            }
        )
    return items


def test_generate_report_writes_valid_report(tmp_path: Path) -> None:
    profile_path, billing_path = _seed_inputs(tmp_path)
    report_path = tmp_path / "cost_optimization_report.json"
    recs = _sample_recommendations(6)
    client = FakeLLMClient([json.dumps(recs)])

    report = generate_cost_optimization_report(
        profile_path, billing_path, report_path, client=client
    )

    assert isinstance(report, CostOptimizationReport)
    assert report.project_name == "Ecommerce Market Analysis Tool"
    assert report.analysis.total_monthly_cost == 4500.0
    assert report.analysis.budget == 3000.0
    assert report.analysis.budget_variance == 1500.0
    assert report.analysis.is_over_budget is True
    assert len(report.recommendations) == 6
    assert report.summary["total_potential_savings"] == 2400.0
    assert report.summary["recommendations_count"] == 6
    assert "not guaranteed" in report.summary["savings_disclaimer"].lower()

    saved = read_json_file(report_path)
    assert saved["project_name"] == "Ecommerce Market Analysis Tool"
    assert len(saved["recommendations"]) == 6


def test_generate_report_unwraps_dict_wrapper(tmp_path: Path) -> None:
    profile_path, billing_path = _seed_inputs(tmp_path)
    report_path = tmp_path / "cost_optimization_report.json"
    client = FakeLLMClient([json.dumps({"recommendations": _sample_recommendations(7)})])

    report = generate_cost_optimization_report(
        profile_path, billing_path, report_path, client=client
    )
    assert len(report.recommendations) == 7


def test_generate_report_retries_on_validation_error(tmp_path: Path) -> None:
    profile_path, billing_path = _seed_inputs(tmp_path)
    report_path = tmp_path / "cost_optimization_report.json"
    bad = _sample_recommendations(5)
    good = _sample_recommendations(6)
    client = FakeLLMClient([json.dumps(bad), json.dumps(good)])

    report = generate_cost_optimization_report(
        profile_path, billing_path, report_path, client=client
    )

    assert len(report.recommendations) == 6
    assert len(client.calls) == 2


def test_validate_recommendations_rejects_count_out_of_bounds() -> None:
    with pytest.raises(ValueError, match="6 to 10"):
        validate_recommendations(_sample_recommendations(5))

    with pytest.raises(ValueError, match="6 to 10"):
        validate_recommendations(_sample_recommendations(11))


def test_generate_report_fails_gracefully_on_bad_output(tmp_path: Path) -> None:
    profile_path, billing_path = _seed_inputs(tmp_path)
    report_path = tmp_path / "cost_optimization_report.json"
    bad_savings = _sample_recommendations(6)
    bad_savings[0]["potential_savings"] = 5000.0
    client = FakeLLMClient(["not json", json.dumps(bad_savings), "still invalid"])

    with pytest.raises(RecommendationError):
        generate_cost_optimization_report(
            profile_path, billing_path, report_path, client=client
        )

    assert len(client.calls) == 3
    assert not report_path.exists()


def test_generate_report_fails_on_missing_inputs_or_client_error(tmp_path: Path) -> None:
    with pytest.raises(RecommendationError):
        generate_cost_optimization_report(
            tmp_path / "missing_profile.json",
            tmp_path / "missing_billing.json",
            tmp_path / "report.json",
            client=FakeLLMClient([]),
        )

    profile_path, billing_path = _seed_inputs(tmp_path)
    with pytest.raises(RecommendationError, match="HTTP 500"):
        generate_cost_optimization_report(
            profile_path,
            billing_path,
            tmp_path / "report.json",
            client=FakeLLMClient([LLMClientError("HTTP 500 server error")]),
        )
