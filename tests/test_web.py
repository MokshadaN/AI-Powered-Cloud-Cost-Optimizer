from http import HTTPStatus
import json
from pathlib import Path

from app.cli import AppPaths
from app.llm.client import LLMClientError
from app.web import dispatch_request, parse_args


class FakeWebLLMClient:
    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)

    def complete(self, messages: list[dict[str, str]]) -> str:
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _make_paths(tmp_path: Path) -> AppPaths:
    return AppPaths(
        description=tmp_path / "data" / "project_description.txt",
        profile=tmp_path / "data" / "project_profile.json",
        billing=tmp_path / "data" / "mock_billing.json",
        report=tmp_path / "reports" / "cost_optimization_report.json",
        export=tmp_path / "reports" / "cost_optimization_report_export.json",
    )


def _sample_responses() -> list[str]:
    profile = {
        "name": "Web Demo App",
        "budget_inr_per_month": 30000,
        "description": "Cloud web application.",
        "tech_stack": {"backend": "FastAPI", "database": "PostgreSQL"},
        "non_functional_requirements": ["Scalability"],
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
        "Monitoring",
        "Monitoring",
        "Compute",
    ]
    billing = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"web-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 100.0,
            "unit": "hours",
            "cost_inr": 2000.0,
            "desc": f"{service} item {idx}",
        }
        for idx, service in enumerate(services, start=1)
    ]
    recommendations = [
        {
            "title": f"Web Saving {idx}",
            "service": "Compute" if idx % 2 == 0 else "Database",
            "current_cost": 8000.0,
            "potential_savings": 1500.0,
            "recommendation_type": "right_sizing",
            "description": "Optimize workload allocation.",
            "implementation_effort": "low",
            "risk_level": "low",
            "steps": ["Inspect usage", "Adjust sizing"],
            "cloud_providers": ["AWS", "Azure", "GCP"],
        }
        for idx in range(1, 7)
    ]
    return [json.dumps(profile), json.dumps(billing), json.dumps(recommendations)]


def test_web_ui_and_full_pipeline_endpoints(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    client = FakeWebLLMClient(_sample_responses())

    status, body, ctype, _ = dispatch_request("GET", "/", paths=paths, client=client)
    assert status == HTTPStatus.OK
    assert "text/html" in ctype
    html_text = body.decode("utf-8")
    assert "AI Cloud Cost Optimizer" in html_text
    assert "clearDisplayedResults" in html_text

    status, body, _, _ = dispatch_request("GET", "/api/state", paths=paths, client=client)
    assert status == HTTPStatus.OK
    assert json.loads(body.decode("utf-8"))["report"] is None

    status, _, _, _ = dispatch_request(
        "GET", "/api/export?format=json", paths=paths, client=client
    )
    assert status == HTTPStatus.NOT_FOUND

    req_body = json.dumps(
        {
            "description": "Build a cloud web app with budget 30000 INR.",
            "cloud_provider": "cloud-agnostic",
        }
    ).encode("utf-8")
    status, body, _, _ = dispatch_request(
        "POST", "/api/analyze", req_body, paths=paths, client=client
    )
    assert status == HTTPStatus.OK
    analyzed = json.loads(body.decode("utf-8"))
    assert analyzed["profile"]["name"] == "Web Demo App"
    assert len(analyzed["billing"]) == 12
    assert analyzed["report"]["analysis"]["total_monthly_cost"] == 24000.0
    assert paths.report.is_file()

    status, body, _, _ = dispatch_request("GET", "/api/state", paths=paths, client=client)
    assert status == HTTPStatus.OK
    assert json.loads(body.decode("utf-8"))["report"]["project_name"] == "Web Demo App"

    status, body, _, headers = dispatch_request(
        "GET", "/api/export?format=json", paths=paths, client=client
    )
    assert status == HTTPStatus.OK
    assert json.loads(body.decode("utf-8"))["project_name"] == "Web Demo App"
    assert "cost_optimization_report.json" in headers["Content-Disposition"]

    status, body, _, _ = dispatch_request(
        "GET", "/api/export?format=txt", paths=paths, client=client
    )
    assert status == HTTPStatus.OK
    assert "Project: Web Demo App" in body.decode("utf-8")

    status, body, _, _ = dispatch_request(
        "GET", "/api/export?format=html", paths=paths, client=client
    )
    assert status == HTTPStatus.OK
    assert "<!DOCTYPE html>" in body.decode("utf-8")

    status, _, _, _ = dispatch_request(
        "GET", "/api/export?format=csv", paths=paths, client=client
    )
    assert status == HTTPStatus.BAD_REQUEST


def test_web_analyze_validation_and_llm_errors(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    client = FakeWebLLMClient([LLMClientError("Provider timeout")])

    status, _, _, _ = dispatch_request(
        "POST",
        "/api/analyze",
        json.dumps({"description": "   "}).encode("utf-8"),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.BAD_REQUEST

    status, _, _, _ = dispatch_request(
        "POST",
        "/api/analyze",
        json.dumps({"description": "Valid text", "cloud_provider": "invalid"}).encode(
            "utf-8"
        ),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.BAD_REQUEST

    status, body, _, _ = dispatch_request(
        "POST",
        "/api/analyze",
        json.dumps({"description": "Valid text", "cloud_provider": "aws"}).encode(
            "utf-8"
        ),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.BAD_GATEWAY
    assert "Provider timeout" in json.loads(body.decode("utf-8"))["error"]


def test_web_step_by_step_endpoints(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    client = FakeWebLLMClient(_sample_responses())

    status, body, _, _ = dispatch_request(
        "POST",
        "/api/steps/profile",
        json.dumps({"description": "Web app with budget 30000 INR."}).encode("utf-8"),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.OK
    assert json.loads(body.decode("utf-8"))["profile"]["name"] == "Web Demo App"

    status, body, _, _ = dispatch_request(
        "POST",
        "/api/steps/billing",
        json.dumps({"cloud_provider": "azure"}).encode("utf-8"),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.OK
    assert len(json.loads(body.decode("utf-8"))["billing"]) == 12

    status, body, _, _ = dispatch_request(
        "POST",
        "/api/steps/report",
        b"{}",
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.OK
    report_payload = json.loads(body.decode("utf-8"))["report"]
    assert report_payload["project_name"] == "Web Demo App"
    assert len(report_payload["recommendations"]) == 6


def test_web_step_endpoints_validation_and_errors(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    client = FakeWebLLMClient([LLMClientError("Rate limit")])

    status, _, _, _ = dispatch_request(
        "POST",
        "/api/steps/profile",
        json.dumps({"description": ""}).encode("utf-8"),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.BAD_REQUEST

    status, _, _, _ = dispatch_request(
        "POST",
        "/api/steps/billing",
        json.dumps({"cloud_provider": "bad"}).encode("utf-8"),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.BAD_REQUEST

    status, body, _, _ = dispatch_request(
        "POST",
        "/api/steps/profile",
        json.dumps({"description": "Valid description."}).encode("utf-8"),
        paths=paths,
        client=client,
    )
    assert status == HTTPStatus.BAD_GATEWAY
    assert "Rate limit" in json.loads(body.decode("utf-8"))["error"]


def test_web_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8000
