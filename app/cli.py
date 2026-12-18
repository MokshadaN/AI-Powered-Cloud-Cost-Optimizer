from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from app.llm.client import LLMClient
from app.services.billing_generator import (
    DEFAULT_BILLING_PATH,
    BillingGenerationError,
    generate_mock_billing,
)
from app.services.profile_extractor import (
    DEFAULT_DESCRIPTION_PATH,
    DEFAULT_PROFILE_PATH,
    ProfileExtractionError,
    extract_project_profile,
    save_project_description,
)
from app.services.recommendation_engine import (
    DEFAULT_REPORT_PATH,
    RecommendationError,
    generate_cost_optimization_report,
)
from app.utils.file_handler import read_json_file, write_json_file, write_text_file
from app.utils.html_report import render_report_html
from app.validators.schemas import CostOptimizationReport

DEFAULT_EXPORT_PATH = Path("reports/cost_optimization_report_export.json")

MENU_TEXT = """
========================================
       AI CLOUD COST OPTIMIZER
========================================

1. Enter a new project description
2. Run Complete Cost Analysis
3. View Recommendations
4. Export Report
5. Exit
""".strip()


@dataclass
class AppPaths:
    description: Path = DEFAULT_DESCRIPTION_PATH
    profile: Path = DEFAULT_PROFILE_PATH
    billing: Path = DEFAULT_BILLING_PATH
    report: Path = DEFAULT_REPORT_PATH
    export: Path = DEFAULT_EXPORT_PATH
    cloud_provider: str = "cloud-agnostic"


def _read_multiline_description(input_fn: Callable[[str], str]) -> str:
    lines: list[str] = []
    prompt = "Enter project description (press Enter on an empty line to finish): "
    while True:
        try:
            line = input_fn(prompt if not lines else "")
        except EOFError:
            break
        if not line.strip():
            break
        lines.append(line)
    return "\n".join(lines).strip()


def format_report(report: CostOptimizationReport) -> str:
    analysis = report.analysis
    status = "OVER BUDGET" if analysis.is_over_budget else "WITHIN BUDGET"
    lines = [
        f"Project: {report.project_name}",
        f"Total Monthly Cost: INR {analysis.total_monthly_cost:,.2f}",
        f"Monthly Budget:     INR {analysis.budget:,.2f}",
        f"Budget Variance:    INR {analysis.budget_variance:+,.2f} ({status})",
        "",
        "Cost by Service:",
    ]
    for service, cost in analysis.service_costs.items():
        marker = " [HIGH]" if service in analysis.high_cost_services else ""
        lines.append(f"  - {service}: INR {cost:,.2f}{marker}")

    lines.append("")
    lines.append(f"Recommendations ({len(report.recommendations)}):")
    for idx, rec in enumerate(report.recommendations, start=1):
        providers = ", ".join(rec.cloud_providers)
        lines.extend(
            [
                f"{idx}. {rec.title} [{rec.service} | {rec.recommendation_type}]",
                f"   Current Cost: INR {rec.current_cost:,.2f} | "
                f"Est. Potential Savings: INR {rec.potential_savings:,.2f}",
                f"   Effort: {rec.implementation_effort} | Risk: {rec.risk_level} | "
                f"Providers: {providers}",
                f"   Description: {rec.description}",
                "   Steps:",
            ]
        )
        for step in rec.steps:
            lines.append(f"     * {step}")

    total_savings = report.summary.get("total_potential_savings", 0.0)
    savings_pct = report.summary.get("savings_percentage", 0.0)
    disclaimer = report.summary.get(
        "savings_disclaimer",
        "Potential savings are estimates, not guaranteed reductions.",
    )
    lines.extend(
        [
            "",
            f"Total Estimated Potential Savings: INR {float(total_savings):,.2f} "
            f"({float(savings_pct):.2f}%)",
            f"Note: {disclaimer}",
        ]
    )
    return "\n".join(lines)


def _load_existing_report(report_path: Path) -> CostOptimizationReport:
    raw = read_json_file(report_path)
    return CostOptimizationReport.model_validate(raw)


def handle_enter_description(
    paths: AppPaths,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> None:
    description = _read_multiline_description(input_fn)
    try:
        saved_path = save_project_description(description, paths.description)
    except ProfileExtractionError as exc:
        output_fn(f"Error: {exc}")
        return
    output_fn(f"Project description saved to {saved_path}")


def handle_run_analysis(
    paths: AppPaths,
    output_fn: Callable[[str], None],
    client: LLMClient | None = None,
) -> None:
    try:
        output_fn("Step 1/3: Extracting project profile...")
        profile = extract_project_profile(
            paths.description,
            paths.profile,
            client=client,
        )
        output_fn(
            f"  Profile saved to {paths.profile} "
            f"(Project: {profile.name}, Budget: INR {profile.budget_inr_per_month:,})"
        )

        output_fn("Step 2/3: Generating synthetic cloud billing records...")
        records = generate_mock_billing(
            paths.profile,
            paths.billing,
            client=client,
            cloud_provider=paths.cloud_provider,
        )
        total_cost = sum(record.cost_inr for record in records)
        output_fn(
            f"  Generated {len(records)} records in {paths.billing} "
            f"(Total: INR {total_cost:,.2f})"
        )

        output_fn("Step 3/3: Analyzing costs and generating recommendations...")
        report = generate_cost_optimization_report(
            paths.profile,
            paths.billing,
            paths.report,
            client=client,
        )
        output_fn(
            f"  Report saved to {paths.report} "
            f"({len(report.recommendations)} recommendations)"
        )
    except (ProfileExtractionError, BillingGenerationError, RecommendationError) as exc:
        output_fn(f"Error: {exc}")


def handle_view_recommendations(
    paths: AppPaths,
    output_fn: Callable[[str], None],
) -> None:
    try:
        report = _load_existing_report(paths.report)
    except FileNotFoundError:
        output_fn(
            f"Report not found at {paths.report}. "
            "Run Complete Cost Analysis (option 2) first."
        )
        return
    except (ValueError, ValidationError) as exc:
        output_fn(f"Error reading report: {exc}")
        return

    output_fn(format_report(report))


def handle_export_report(
    paths: AppPaths,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> None:
    try:
        report = _load_existing_report(paths.report)
    except FileNotFoundError:
        output_fn(
            f"Report not found at {paths.report}. "
            "Run Complete Cost Analysis (option 2) first."
        )
        return
    except (ValueError, ValidationError) as exc:
        output_fn(f"Error reading report: {exc}")
        return

    raw_target = input_fn(
        f"Enter export file path (press Enter for {paths.export}; supports .json, .txt, .html): "
    ).strip()
    target = Path(raw_target) if raw_target else paths.export

    try:
        suffix = target.suffix.lower()
        if suffix == ".txt":
            write_text_file(target, format_report(report) + "\n")
        elif suffix in {".html", ".htm"}:
            write_text_file(target, render_report_html(report))
        else:
            write_json_file(target, report)
    except OSError as exc:
        output_fn(f"Error exporting report: {exc}")
        return

    output_fn(f"Report exported to {target}")


def run_cli(
    *,
    paths: AppPaths | None = None,
    client: LLMClient | None = None,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> None:
    active_paths = paths or AppPaths()

    while True:
        output_fn("")
        output_fn(MENU_TEXT)
        output_fn("")
        try:
            choice = input_fn("Choose an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            output_fn("\nExiting AI Cloud Cost Optimizer.")
            return

        if choice == "1":
            handle_enter_description(active_paths, input_fn, output_fn)
        elif choice == "2":
            handle_run_analysis(active_paths, output_fn, client=client)
        elif choice == "3":
            handle_view_recommendations(active_paths, output_fn)
        elif choice == "4":
            handle_export_report(active_paths, input_fn, output_fn)
        elif choice == "5":
            output_fn("Exiting AI Cloud Cost Optimizer.")
            return
        else:
            output_fn("Invalid option. Please choose a number between 1 and 5.")
