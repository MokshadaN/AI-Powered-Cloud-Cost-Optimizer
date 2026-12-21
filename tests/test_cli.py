import io
import json
from pathlib import Path
import time

from app.cli import AppPaths, _progress_spinner, handle_run_analysis, run_cli
from app.config import Settings
from app.llm.client import LLMClientError
from app.services.profile_extractor import save_project_description
from app.utils.file_handler import read_json_file


class FakePipelineLLMClient:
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


def _sample_pipeline_responses() -> list[str]:
    profile = {
        "name": "Food Delivery App",
        "budget_inr_per_month": 50000,
        "description": "Food delivery platform for 10k users.",
        "tech_stack": {
            "backend": "Node.js",
            "database": "PostgreSQL",
            "storage": "Object Storage",
        },
        "non_functional_requirements": ["Scalability", "Cost efficiency"],
    }
    billing = [
        {
            "month": "2025-01",
            "service": service,
            "resource_id": f"res-{idx:02d}",
            "region": "ap-south-1",
            "usage_type": "on-demand",
            "usage_quantity": 100.0,
            "unit": "hours",
            "cost_inr": 4500.0,
            "desc": f"{service} workload {idx}",
        }
        for idx, service in enumerate(
            [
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
            ],
            start=1,
        )
    ]
    recommendations = [
        {
            "title": f"Optimize resource {idx}",
            "service": "Compute" if idx % 2 == 0 else "Database",
            "current_cost": 9000.0,
            "potential_savings": 2000.0,
            "recommendation_type": "right_sizing",
            "description": "Right-size instances based on utilization.",
            "implementation_effort": "low",
            "risk_level": "low",
            "steps": ["Inspect utilization", "Resize capacity"],
            "cloud_providers": ["AWS", "Azure", "GCP"],
        }
        for idx in range(1, 7)
    ]
    return [
        json.dumps(profile),
        json.dumps(billing),
        json.dumps(recommendations),
    ]


def test_cli_full_end_to_end_workflow(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    custom_txt_export = tmp_path / "reports" / "summary.txt"
    inputs = iter(
        [
            "1",
            "Build a food delivery app for 10,000 users.",
            "Budget: 50000 INR/month with Node.js and PostgreSQL.",
            "",
            "2",
            "3",
            "4",
            "",
            "4",
            str(custom_txt_export),
            "5",
        ]
    )
    outputs: list[str] = []
    client = FakePipelineLLMClient(_sample_pipeline_responses())

    run_cli(
        paths=paths,
        client=client,
        input_fn=lambda prompt: next(inputs),
        output_fn=outputs.append,
    )

    joined = "\n".join(outputs)
    assert paths.description.is_file()
    assert paths.profile.is_file()
    assert paths.billing.is_file()
    assert paths.report.is_file()
    assert paths.export.is_file()
    assert custom_txt_export.is_file()

    assert "Project: Food Delivery App" in joined
    assert "OVER BUDGET" in joined
    assert "Optimize resource 1" in joined
    assert "not guaranteed" in joined.lower()
    assert read_json_file(paths.export)["project_name"] == "Food Delivery App"
    assert "Cost by Service:" in custom_txt_export.read_text(encoding="utf-8")


def test_cli_handles_missing_files_and_invalid_inputs(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    inputs = iter(
        [
            "9",
            "1",
            "",
            "2",
            "3",
            "4",
            "5",
        ]
    )
    outputs: list[str] = []

    run_cli(
        paths=paths,
        client=FakePipelineLLMClient([]),
        input_fn=lambda prompt: next(inputs),
        output_fn=outputs.append,
    )

    joined = "\n".join(outputs)
    assert "Invalid option" in joined
    assert "Project description cannot be empty" in joined
    assert "File not found" in joined
    assert "Report not found" in joined
    assert "Exiting AI Cloud Cost Optimizer" in joined


def test_cli_handles_llm_error_during_analysis(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    inputs = iter(
        [
            "1",
            "Simple cloud web app.",
            "",
            "2",
            "5",
        ]
    )
    outputs: list[str] = []
    client = FakePipelineLLMClient([LLMClientError("Invalid API key")])

    run_cli(
        paths=paths,
        client=client,
        input_fn=lambda prompt: next(inputs),
        output_fn=outputs.append,
    )

    joined = "\n".join(outputs)
    assert "Error: Invalid API key" in joined
    assert "Exiting AI Cloud Cost Optimizer" in joined


def test_progress_spinner_animates_on_tty() -> None:
    class FakeTTY(io.StringIO):
        def isatty(self) -> bool:
            return True

    stream = FakeTTY()
    with _progress_spinner("Calling LLM...", print, stream=stream, interval=0.01):
        time.sleep(0.05)

    rendered = stream.getvalue()
    assert "[|]" in rendered
    assert "Calling LLM..." in rendered
    assert rendered.endswith("\r")


def test_handle_run_analysis_prints_informative_progress(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    save_project_description("Food delivery app with Node.js and PostgreSQL.", paths.description)

    client = FakePipelineLLMClient(_sample_pipeline_responses())
    client.settings = Settings(
        _env_file=None,
        GEMINI_API_KEY="gem-key",
        GROQ_API_KEY="groq-key",
    )
    outputs: list[str] = []

    handle_run_analysis(paths, outputs.append, client=client)

    joined = "\n".join(outputs)
    assert "Active LLM chain: gemini (gemini-2.5-flash) -> groq (openai/gpt-oss-120b)" in joined
    assert "Extracting profile..." in joined
    assert "Generating billing..." in joined
    assert "Generating recommendations..." in joined
    assert "12 records, Total: INR 54,000.00" in joined
    assert "OVER BUDGET, Variance: INR +4,000.00" in joined
    assert "Analysis complete in" in joined


def test_export_report_supports_format_shortcuts_and_rejects_bad_ext(tmp_path: Path) -> None:
    paths = _make_paths(tmp_path)
    save_project_description("Food delivery app with Node.js and PostgreSQL.", paths.description)
    client = FakePipelineLLMClient(_sample_pipeline_responses())
    outputs: list[str] = []

    handle_run_analysis(paths, outputs.append, client=client)

    from app.cli import handle_export_report

    export_outputs: list[str] = []
    handle_export_report(paths, lambda prompt: "html", export_outputs.append)
    handle_export_report(paths, lambda prompt: "report.csv", export_outputs.append)

    html_export = paths.export.with_suffix(".html")
    assert html_export.is_file()
    assert "Unsupported export format '.csv'" in "\n".join(export_outputs)
