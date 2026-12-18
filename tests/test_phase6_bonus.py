import json
from pathlib import Path

import pytest

from app.cli import AppPaths, run_cli
from app.main import parse_args
from app.services.billing_generator import (
    BillingGenerationError,
    generate_mock_billing,
    validate_billing_records,
)
from app.utils.file_handler import write_json_file
from app.utils.html_report import render_report_html
from app.validators.schemas import CostAnalysis, CostOptimizationReport, Recommendation


class CaptureLLMClient:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        return self._responses.pop(0)


def _sample_report(project_name: str = "Cloud App <Prod>") -> CostOptimizationReport:
    analysis = CostAnalysis(
        total_monthly_cost=12000.0,
        budget=10000.0,
        budget_variance=2000.0,
        service_costs={"Compute": 8000.0, "Storage": 4000.0},
        high_cost_services={"Compute": 8000.0},
        is_over_budget=True,
    )
    recs = [
        Recommendation(
            title=f"Optimize item {idx}",
            service="Compute" if idx % 2 == 0 else "Storage",
            current_cost=4000.0,
            potential_savings=1000.0,
            recommendation_type="right_sizing",
            description="Adjust resource allocation.",
            implementation_effort="low",
            risk_level="low",
            steps=["Audit metrics", "Resize capacity"],
            cloud_providers=["AWS", "Azure", "GCP"],
        )
        for idx in range(1, 7)
    ]
    return CostOptimizationReport(
        project_name=project_name,
        analysis=analysis,
        recommendations=recs,
        summary={
            "total_potential_savings": 6000.0,
            "savings_percentage": 50.0,
            "recommendations_count": 6,
            "high_impact_recommendations": 0,
            "savings_disclaimer": "Potential savings are estimates, not guaranteed reductions.",
        },
    )


def _provider_records(services: list[str], region: str) -> list[dict[str, object]]:
    return [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"res-{idx:02d}",
            "region": region,
            "usage_type": "on-demand",
            "usage_quantity": 100.0,
            "unit": "hours",
            "cost_inr": 2000.0,
            "desc": f"{service} workload {idx}",
        }
        for idx, service in enumerate(services, start=1)
    ]


def test_render_report_html_escapes_and_includes_sections() -> None:
    report = _sample_report("App <script>alert(1)</script>")
    rendered = render_report_html(report)

    assert "<!DOCTYPE html>" in rendered
    assert "<script>alert(1)</script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "Over Budget" in rendered
    assert "Optimize item 1" in rendered
    assert "not guaranteed" in rendered.lower()


def test_cli_exports_html_report(tmp_path: Path) -> None:
    report = _sample_report("Demo App")
    report_path = tmp_path / "reports" / "cost_optimization_report.json"
    html_path = tmp_path / "reports" / "report.html"
    write_json_file(report_path, report)

    paths = AppPaths(
        description=tmp_path / "data" / "project_description.txt",
        profile=tmp_path / "data" / "project_profile.json",
        billing=tmp_path / "data" / "mock_billing.json",
        report=report_path,
        export=tmp_path / "reports" / "export.json",
    )
    inputs = iter(["4", str(html_path), "5"])
    outputs: list[str] = []

    run_cli(
        paths=paths,
        client=CaptureLLMClient([]),
        input_fn=lambda prompt: next(inputs),
        output_fn=outputs.append,
    )

    assert html_path.is_file()
    html_content = html_path.read_text(encoding="utf-8")
    assert "Cloud Cost Optimization Report: Demo App" in html_content


def test_azure_and_gcp_billing_generation_and_validation(tmp_path: Path) -> None:
    profile_path = tmp_path / "project_profile.json"
    write_json_file(
        profile_path,
        {
            "name": "Multi Cloud App",
            "budget_inr_per_month": 30000,
            "description": "Cloud web service.",
            "tech_stack": {"backend": "Python", "database": "PostgreSQL"},
            "non_functional_requirements": ["Monitoring"],
        },
    )

    azure_services = [
        "Azure VM",
        "Azure App Service",
        "Azure Functions",
        "Azure SQL",
        "Azure Cosmos DB",
        "Azure Blob Storage",
        "Azure Files",
        "Azure Load Balancer",
        "Azure Virtual Network",
        "Azure Monitor",
        "Application Insights",
        "Azure VM",
    ]
    azure_client = CaptureLLMClient(
        [json.dumps(_provider_records(azure_services, "centralindia"))]
    )
    azure_records = generate_mock_billing(
        profile_path,
        tmp_path / "azure_billing.json",
        client=azure_client,
        cloud_provider="azure",
    )
    assert len(azure_records) == 12
    assert "Microsoft Azure" in azure_client.calls[0][1]["content"]

    gcp_services = [
        "Compute Engine",
        "Cloud Run",
        "Cloud Functions",
        "Cloud SQL",
        "Firestore",
        "Cloud Storage",
        "Cloud Storage",
        "Cloud Load Balancing",
        "Cloud CDN",
        "Cloud Monitoring",
        "Cloud Logging",
        "Compute Engine",
    ]
    validated_gcp = validate_billing_records(
        _provider_records(gcp_services, "asia-south1")
    )
    assert len(validated_gcp) == 12


def test_billing_generator_rejects_unsupported_provider(tmp_path: Path) -> None:
    profile_path = tmp_path / "project_profile.json"
    write_json_file(
        profile_path,
        {
            "name": "App",
            "budget_inr_per_month": 10000,
            "description": "Simple app.",
            "tech_stack": {"backend": "Python"},
            "non_functional_requirements": [],
        },
    )
    with pytest.raises(BillingGenerationError, match="Unsupported cloud provider"):
        generate_mock_billing(
            profile_path,
            tmp_path / "billing.json",
            client=CaptureLLMClient([]),
            cloud_provider="unsupported",
        )


def test_main_parse_args_accepts_provider() -> None:
    default_args = parse_args([])
    assert default_args.provider == "cloud-agnostic"

    gcp_args = parse_args(["--provider", "gcp"])
    assert gcp_args.provider == "gcp"
