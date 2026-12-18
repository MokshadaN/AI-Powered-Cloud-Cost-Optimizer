import json
from pathlib import Path

import pytest

from app.cli import AppPaths, run_cli
from app.config import Settings
from app.llm.client import LLMClient, LLMClientError
from app.services.billing_generator import BillingGenerationError, generate_mock_billing
from app.services.cost_analyzer import CostAnalysisError, analyze_costs_from_files
from app.services.profile_extractor import (
    ProfileExtractionError,
    extract_project_profile,
    save_project_description,
)
from app.services.recommendation_engine import (
    RecommendationError,
    generate_cost_optimization_report,
)
from app.utils.file_handler import read_json_file

TESTS_DIR = Path(__file__).resolve().parent


class StubLLMClient:
    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)

    def complete(self, messages: list[dict[str, str]]) -> str:
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _load_case(folder_name: str) -> tuple[str, dict[str, object]]:
    case_dir = TESTS_DIR / folder_name
    raw_input = (case_dir / "input.txt").read_text(encoding="utf-8")
    expected = json.loads((case_dir / "expected_output.txt").read_text(encoding="utf-8"))
    return raw_input, expected


@pytest.mark.parametrize(
    "folder_name",
    ["test1_profile_extraction_1", "test2_profile_extraction_2"],
)
def test_profile_extraction_cases(tmp_path: Path, folder_name: str) -> None:
    raw_input, expected = _load_case(folder_name)
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"

    save_project_description(raw_input, desc_path)
    profile = extract_project_profile(
        desc_path,
        profile_path,
        client=StubLLMClient([json.dumps(expected)]),
    )

    assert profile.model_dump() == expected
    assert read_json_file(profile_path) == expected


def test_billing_generation_case(tmp_path: Path) -> None:
    raw_input, expected = _load_case("test3_billing_generation_1")
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    billing_path = tmp_path / "mock_billing.json"

    profile_payload = {
        "name": "SaaS Analytics Dashboard",
        "budget_inr_per_month": 35000,
        "description": "Multi-tenant analytics dashboard for 25,000 monthly users.",
        "tech_stack": {
            "backend": "FastAPI",
            "frontend": "React",
            "database": "PostgreSQL",
            "cache": "Redis",
            "storage": "Object Storage",
        },
        "non_functional_requirements": [
            "High availability",
            "Cost efficiency",
            "Observability",
        ],
    }
    services = [
        "Compute",
        "Compute",
        "Compute",
        "Database",
        "Database",
        "Database",
        "Storage",
        "Storage",
        "Networking",
        "Networking",
        "Monitoring",
        "Monitoring",
    ]
    billing_payload = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"saas-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 720.0,
            "unit": "hours",
            "cost_inr": 2500.0,
            "desc": f"{service} workload {idx}",
        }
        for idx, service in enumerate(services, start=1)
    ]

    client = StubLLMClient([json.dumps(profile_payload), json.dumps(billing_payload)])
    save_project_description(raw_input, desc_path)
    extract_project_profile(desc_path, profile_path, client=client)
    records = generate_mock_billing(profile_path, billing_path, client=client)

    assert expected["min_records"] <= len(records) <= expected["max_records"]
    assert set(expected["required_categories"]) <= {record.service for record in records}
    assert len(read_json_file(billing_path)) == len(records)


def test_cost_analysis_case(tmp_path: Path) -> None:
    raw_input, expected = _load_case("test4_cost_analysis_1")
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    billing_path = tmp_path / "mock_billing.json"

    profile_payload = {
        "name": "Video Transcoding Portal",
        "budget_inr_per_month": 20000,
        "description": "Internal video transcoding portal.",
        "tech_stack": {
            "backend": "Python",
            "database": "PostgreSQL",
            "storage": "Object Storage",
        },
        "non_functional_requirements": ["Monitoring"],
    }
    rows = [
        ("Compute", 4000.0),
        ("Compute", 4000.0),
        ("Compute", 3500.0),
        ("Database", 3500.0),
        ("Database", 1500.0),
        ("Storage", 2000.0),
        ("Storage", 1000.0),
        ("Networking", 2000.0),
        ("Networking", 1000.0),
        ("Monitoring", 1000.0),
        ("Monitoring", 500.0),
        ("Compute", 1000.0),
    ]
    billing_payload = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"vid-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 100.0,
            "unit": "hours",
            "cost_inr": cost,
            "desc": f"{service} component {idx}",
        }
        for idx, (service, cost) in enumerate(rows, start=1)
    ]

    client = StubLLMClient([json.dumps(profile_payload), json.dumps(billing_payload)])
    save_project_description(raw_input, desc_path)
    extract_project_profile(desc_path, profile_path, client=client)
    generate_mock_billing(profile_path, billing_path, client=client)
    _, _, analysis = analyze_costs_from_files(profile_path, billing_path)

    assert analysis.total_monthly_cost == expected["total_monthly_cost"]
    assert analysis.budget == expected["budget"]
    assert analysis.budget_variance == expected["budget_variance"]
    assert analysis.is_over_budget is expected["is_over_budget"]
    assert sum(analysis.service_costs.values()) == analysis.total_monthly_cost
    assert set(expected["high_cost_services"]) <= set(analysis.high_cost_services)


def test_recommendations_case(tmp_path: Path) -> None:
    raw_input, expected = _load_case("test5_recommendations_1")
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    billing_path = tmp_path / "mock_billing.json"
    report_path = tmp_path / "cost_optimization_report.json"

    profile_payload = {
        "name": "Online Learning Platform",
        "budget_inr_per_month": 40000,
        "description": "Online learning platform with video lectures and quizzes.",
        "tech_stack": {
            "backend": "Django",
            "frontend": "React",
            "database": "PostgreSQL",
            "storage": "Object Storage",
        },
        "non_functional_requirements": ["Cost efficiency", "Scalability"],
    }
    rows = [
        ("Compute", 6000.0),
        ("Compute", 5000.0),
        ("Compute", 4000.0),
        ("Database", 5500.0),
        ("Database", 4500.0),
        ("Storage", 4000.0),
        ("Storage", 3000.0),
        ("Networking", 4500.0),
        ("Networking", 3500.0),
        ("Monitoring", 3000.0),
        ("Monitoring", 2000.0),
        ("Compute", 1000.0),
    ]
    billing_payload = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"edu-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 200.0,
            "unit": "hours",
            "cost_inr": cost,
            "desc": f"{service} service {idx}",
        }
        for idx, (service, cost) in enumerate(rows, start=1)
    ]
    rec_specs = [
        ("Right-size compute servers", "Compute", 16000.0, 3200.0, "right_sizing", ["AWS", "Azure"]),
        ("Use free-tier staging", "Compute", 1000.0, 1000.0, "free_tier", ["AWS"]),
        ("Adopt Prometheus monitoring", "Monitoring", 5000.0, 2500.0, "open_source", ["Open Source"]),
        ("Enable storage lifecycle tiering", "Storage", 7000.0, 2100.0, "optimization", ["AWS", "GCP"]),
        ("Evaluate GCP Cloud CDN egress", "Networking", 8000.0, 2000.0, "alternative_provider", ["GCP"]),
        ("Move batch grading to serverless", "Compute", 4000.0, 1600.0, "architecture", ["AWS", "Azure", "GCP"]),
        ("Tune database read pool", "Database", 10000.0, 2000.0, "optimization", ["Azure", "GCP"]),
    ]
    rec_payload = [
        {
            "title": title,
            "service": service,
            "current_cost": current,
            "potential_savings": savings,
            "recommendation_type": rec_type,
            "description": f"Estimated optimization for {service}.",
            "implementation_effort": "medium",
            "risk_level": "low",
            "steps": ["Inspect baseline", "Apply optimization", "Verify cost"],
            "cloud_providers": providers,
        }
        for title, service, current, savings, rec_type, providers in rec_specs
    ]

    client = StubLLMClient(
        [json.dumps(profile_payload), json.dumps(billing_payload), json.dumps(rec_payload)]
    )
    save_project_description(raw_input, desc_path)
    extract_project_profile(desc_path, profile_path, client=client)
    generate_mock_billing(profile_path, billing_path, client=client)
    report = generate_cost_optimization_report(
        profile_path, billing_path, report_path, client=client
    )

    assert expected["min_recommendations"] <= len(report.recommendations) <= expected["max_recommendations"]
    providers = {p for rec in report.recommendations for p in rec.cloud_providers}
    assert set(expected["required_providers"]) <= providers
    assert all(rec.potential_savings <= rec.current_cost for rec in report.recommendations)
    if expected["savings_not_guaranteed"]:
        assert "not guaranteed" in report.summary["savings_disclaimer"].lower()


def test_cli_workflow_case(tmp_path: Path) -> None:
    raw_input, expected = _load_case("test6_cli_workflow_1")
    lines = raw_input.splitlines()
    paths = AppPaths(
        description=tmp_path / "data" / "project_description.txt",
        profile=tmp_path / "data" / "project_profile.json",
        billing=tmp_path / "data" / "mock_billing.json",
        report=tmp_path / "reports" / "cost_optimization_report.json",
        export=tmp_path / "reports" / "cost_optimization_report_export.json",
    )
    profile_payload = {
        "name": "Telemedicine Consultation App",
        "budget_inr_per_month": 60000,
        "description": "Telemedicine platform for clinics.",
        "tech_stack": {
            "backend": "FastAPI",
            "frontend": "React",
            "database": "PostgreSQL",
            "storage": "Object Storage",
        },
        "non_functional_requirements": ["Reliability", "Security"],
    }
    services = [
        "Compute",
        "Compute",
        "Compute",
        "Database",
        "Database",
        "Storage",
        "Storage",
        "Networking",
        "Networking",
        "Networking",
        "Monitoring",
        "Monitoring",
    ]
    billing_payload = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"med-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 300.0,
            "unit": "hours",
            "cost_inr": 4000.0,
            "desc": f"{service} service {idx}",
        }
        for idx, service in enumerate(services, start=1)
    ]
    rec_payload = [
        {
            "title": f"Clinic Optimization {idx}",
            "service": "Compute" if idx % 2 == 0 else "Networking",
            "current_cost": 12000.0,
            "potential_savings": 2500.0,
            "recommendation_type": "optimization",
            "description": "Reduce operational cloud cost.",
            "implementation_effort": "low",
            "risk_level": "low",
            "steps": ["Review metrics", "Apply change"],
            "cloud_providers": ["AWS", "Azure", "GCP"],
        }
        for idx in range(1, 7)
    ]

    scripted_inputs = iter(["1", *lines, "", "2", "3", "5"])
    outputs: list[str] = []
    client = StubLLMClient(
        [json.dumps(profile_payload), json.dumps(billing_payload), json.dumps(rec_payload)]
    )

    run_cli(
        paths=paths,
        client=client,
        input_fn=lambda prompt: next(scripted_inputs),
        output_fn=outputs.append,
    )

    joined = "\n".join(outputs)
    for substring in expected["expected_output_substrings"]:
        assert substring in joined
    assert paths.report.is_file()


def test_report_export_case(tmp_path: Path) -> None:
    raw_input, expected = _load_case("test7_report_export_1")
    lines = raw_input.splitlines()
    json_export = tmp_path / "exports" / "report.json"
    txt_export = tmp_path / "exports" / "report.txt"
    paths = AppPaths(
        description=tmp_path / "data" / "project_description.txt",
        profile=tmp_path / "data" / "project_profile.json",
        billing=tmp_path / "data" / "mock_billing.json",
        report=tmp_path / "reports" / "cost_optimization_report.json",
        export=json_export,
    )
    profile_payload = {
        "name": "Fintech Expense Tracker",
        "budget_inr_per_month": 25000,
        "description": "Expense tracker API for small businesses.",
        "tech_stack": {"backend": "Go", "database": "PostgreSQL"},
        "non_functional_requirements": ["Monitoring"],
    }
    services = [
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
        "Database",
    ]
    billing_payload = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"fin-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 100.0,
            "unit": "hours",
            "cost_inr": 2500.0,
            "desc": f"{service} component {idx}",
        }
        for idx, service in enumerate(services, start=1)
    ]
    rec_payload = [
        {
            "title": f"Fintech Saving {idx}",
            "service": "Compute" if idx % 2 == 0 else "Database",
            "current_cost": 7500.0,
            "potential_savings": 1500.0,
            "recommendation_type": "right_sizing",
            "description": "Optimize resource sizing.",
            "implementation_effort": "low",
            "risk_level": "low",
            "steps": ["Analyze load", "Resize"],
            "cloud_providers": ["AWS", "GCP"],
        }
        for idx in range(1, 7)
    ]

    scripted_inputs = iter(["1", *lines, "", "2", "4", "", "4", str(txt_export), "5"])
    outputs: list[str] = []
    client = StubLLMClient(
        [json.dumps(profile_payload), json.dumps(billing_payload), json.dumps(rec_payload)]
    )

    run_cli(
        paths=paths,
        client=client,
        input_fn=lambda prompt: next(scripted_inputs),
        output_fn=outputs.append,
    )

    exported_data = read_json_file(json_export)
    assert exported_data["project_name"] == expected["project_name"]
    assert exported_data["analysis"]["total_monthly_cost"] == expected["total_monthly_cost"]
    assert expected["txt_contains"] in txt_export.read_text(encoding="utf-8")


def test_error_handling_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_input, expected = _load_case("test8_error_handling_1")
    triggered: list[str] = []

    try:
        save_project_description(raw_input, tmp_path / "project_description.txt")
    except ProfileExtractionError as exc:
        triggered.append(type(exc).__name__)

    bad_profile = tmp_path / "bad_profile.json"
    bad_profile.write_text("{corrupt", encoding="utf-8")

    try:
        generate_mock_billing(
            bad_profile,
            tmp_path / "mock_billing.json",
            client=StubLLMClient([]),
        )
    except BillingGenerationError as exc:
        triggered.append(type(exc).__name__)

    try:
        analyze_costs_from_files(bad_profile, tmp_path / "missing_billing.json")
    except CostAnalysisError as exc:
        triggered.append(type(exc).__name__)

    try:
        generate_cost_optimization_report(
            bad_profile,
            tmp_path / "missing_billing.json",
            tmp_path / "report.json",
            client=StubLLMClient([LLMClientError("Unauthorized")]),
        )
    except RecommendationError as exc:
        triggered.append(type(exc).__name__)

    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    empty_settings = Settings(
        _env_file=None,
        LLM_API_KEY="",
        GEMINI_API_KEY="",
        GROQ_API_KEY="",
    )
    try:
        LLMClient(settings=empty_settings)
    except ValueError as exc:
        triggered.append(type(exc).__name__)

    assert triggered == expected["expected_errors"]
