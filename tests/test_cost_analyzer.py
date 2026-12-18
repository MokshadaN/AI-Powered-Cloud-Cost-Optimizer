from pathlib import Path

import pytest

from app.services.cost_analyzer import (
    CostAnalysisError,
    analyze_costs,
    analyze_costs_from_files,
)
from app.utils.file_handler import write_json_file
from app.validators.schemas import BillingRecord, ProjectProfile


def _make_profile(budget: int = 50000) -> ProjectProfile:
    return ProjectProfile(
        name="Food Delivery App",
        budget_inr_per_month=budget,
        description="Food delivery platform.",
        tech_stack={"backend": "Node.js", "database": "PostgreSQL"},
        non_functional_requirements=["Scalability"],
    )


def _make_record(service: str, cost_inr: float, idx: int = 1) -> BillingRecord:
    return BillingRecord(
        month="2025-01",
        service=service,
        resource_id=f"{service.lower()}-{idx:02d}",
        region="ap-south-1",
        usage_type="on-demand",
        usage_quantity=100,
        unit="hours",
        cost_inr=cost_inr,
        desc=f"{service} resource {idx}",
    )


def test_analyze_costs_over_budget_and_sorted_services() -> None:
    profile = _make_profile(budget=10000)
    records = [
        _make_record("Compute", 4500, 1),
        _make_record("Compute", 2500, 2),
        _make_record("Database", 3500, 1),
        _make_record("Storage", 1000, 1),
        _make_record("Monitoring", 500, 1),
    ]

    analysis = analyze_costs(profile, records)

    assert analysis.total_monthly_cost == 12000.0
    assert analysis.budget == 10000.0
    assert analysis.budget_variance == 2000.0
    assert analysis.is_over_budget is True
    assert list(analysis.service_costs.keys()) == [
        "Compute",
        "Database",
        "Storage",
        "Monitoring",
    ]
    assert analysis.service_costs["Compute"] == 7000.0
    assert sum(analysis.service_costs.values()) == pytest.approx(
        analysis.total_monthly_cost
    )
    assert analysis.high_cost_services == {"Compute": 7000.0, "Database": 3500.0}


def test_analyze_costs_under_and_exact_budget() -> None:
    profile = _make_profile(budget=10000)
    under = analyze_costs(profile, [_make_record("Compute", 8500.25)])
    assert under.budget_variance == -1499.75
    assert under.is_over_budget is False

    exact = analyze_costs(profile, [_make_record("Compute", 10000.0)])
    assert exact.budget_variance == 0.0
    assert exact.is_over_budget is False


def test_analyze_costs_rejects_empty_records() -> None:
    with pytest.raises(CostAnalysisError, match="cannot be empty"):
        analyze_costs(_make_profile(), [])


def test_analyze_costs_from_files_reads_and_validates(tmp_path: Path) -> None:
    profile_path = tmp_path / "project_profile.json"
    billing_path = tmp_path / "mock_billing.json"

    write_json_file(profile_path, _make_profile(budget=5000).model_dump())
    write_json_file(
        billing_path,
        [
            _make_record("Compute", 3200, 1).model_dump(),
            _make_record("Database", 2400, 1).model_dump(),
        ],
    )

    profile, records, analysis = analyze_costs_from_files(profile_path, billing_path)
    assert profile.name == "Food Delivery App"
    assert len(records) == 2
    assert analysis.total_monthly_cost == 5600.0
    assert analysis.is_over_budget is True


def test_analyze_costs_from_files_fails_on_missing_file(tmp_path: Path) -> None:
    with pytest.raises(CostAnalysisError):
        analyze_costs_from_files(
            tmp_path / "missing_profile.json",
            tmp_path / "missing_billing.json",
        )
