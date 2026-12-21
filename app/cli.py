from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import shutil
import sys
import threading
import time
from typing import TextIO

from pydantic import ValidationError

from app.config import get_settings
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


def _describe_llm_chain(client: LLMClient | None) -> str:
    try:
        settings = getattr(client, "settings", None) if client is not None else get_settings()
        if settings is None or not hasattr(settings, "get_provider_chain"):
            return ""
        providers = settings.get_provider_chain()
    except Exception:
        return ""
    if not providers:
        return ""
    return " -> ".join(f"{name} ({model})" for name, _, _, model in providers)


@contextmanager
def _progress_spinner(
    label: str,
    output_fn: Callable[[str], None],
    *,
    stream: TextIO | None = None,
    interval: float = 0.2,
) -> Iterator[None]:
    target_stream = stream if stream is not None else sys.stdout
    animate = (
        output_fn is print
        and hasattr(target_stream, "isatty")
        and target_stream.isatty()
    )
    if not animate:
        output_fn(f"  {label}")
        yield
        return

    stop_event = threading.Event()
    started = time.monotonic()
    frames = ("|", "/", "-", "\\")
    max_width = 0

    def _spin() -> None:
        nonlocal max_width
        idx = 0
        while not stop_event.is_set():
            elapsed = int(time.monotonic() - started)
            max_cols = max(20, shutil.get_terminal_size((80, 24)).columns - 1)
            line = f"  [{frames[idx % len(frames)]}] {label} ({elapsed}s)"[:max_cols]
            max_width = min(max_cols, max(max_width, len(line)))
            target_stream.write(f"\r{line.ljust(max_width)}")
            target_stream.flush()
            idx += 1
            stop_event.wait(interval)

    worker = threading.Thread(target=_spin, daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop_event.set()
        worker.join(timeout=1.0)
        if max_width:
            target_stream.write("\r" + (" " * max_width) + "\r")
            target_stream.flush()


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
    total_started = time.monotonic()
    output_fn(f"Starting Complete Cost Analysis (billing mode: {paths.cloud_provider})...")
    chain = _describe_llm_chain(client)
    if chain:
        output_fn(f"  Active LLM chain: {chain}")

    try:
        output_fn("Step 1/3: Extracting project profile...")
        step_started = time.monotonic()
        with _progress_spinner("Extracting profile...", output_fn):
            profile = extract_project_profile(
                paths.description,
                paths.profile,
                client=client,
            )
        step_elapsed = time.monotonic() - step_started
        output_fn(
            f"  Done in {step_elapsed:.1f}s -> {paths.profile} "
            f"({profile.name}, Budget: INR {profile.budget_inr_per_month:,})"
        )

        output_fn("Step 2/3: Generating synthetic cloud billing...")
        step_started = time.monotonic()
        with _progress_spinner("Generating billing...", output_fn):
            records = generate_mock_billing(
                paths.profile,
                paths.billing,
                client=client,
                cloud_provider=paths.cloud_provider,
            )
        step_elapsed = time.monotonic() - step_started
        total_cost = sum(record.cost_inr for record in records)
        output_fn(
            f"  Done in {step_elapsed:.1f}s -> {paths.billing} "
            f"({len(records)} records, Total: INR {total_cost:,.2f})"
        )

        output_fn("Step 3/3: Analyzing costs and recommendations...")
        step_started = time.monotonic()
        with _progress_spinner("Generating recommendations...", output_fn):
            report = generate_cost_optimization_report(
                paths.profile,
                paths.billing,
                paths.report,
                client=client,
            )
        step_elapsed = time.monotonic() - step_started
        analysis = report.analysis
        status = "OVER BUDGET" if analysis.is_over_budget else "WITHIN BUDGET"
        total_savings = float(report.summary.get("total_potential_savings", 0.0))
        savings_pct = float(report.summary.get("savings_percentage", 0.0))
        output_fn(
            f"  Done in {step_elapsed:.1f}s -> {paths.report} "
            f"({status}, Variance: INR {analysis.budget_variance:+,.2f})"
        )
        output_fn(
            f"  {len(report.recommendations)} recommendations | "
            f"Est. Potential Savings: INR {total_savings:,.2f} ({savings_pct:.2f}%)"
        )
        total_elapsed = time.monotonic() - total_started
        output_fn(f"Analysis complete in {total_elapsed:.1f}s.")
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


def _resolve_export_target(raw_target: str, default_export: Path) -> Path:
    cleaned = raw_target.strip()
    if not cleaned:
        return default_export

    lowered = cleaned.lower().lstrip(".")
    if lowered in {"json", "txt", "html", "htm"} and "/" not in cleaned and "\\" not in cleaned:
        ext = "html" if lowered == "htm" else lowered
        return default_export.with_suffix(f".{ext}")

    target = Path(cleaned)
    if not target.suffix:
        return target.with_suffix(default_export.suffix or ".json")
    return target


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
        f"Enter export path or format [json/txt/html] (Enter for {paths.export}): "
    )
    target = _resolve_export_target(raw_target, paths.export)
    suffix = target.suffix.lower()

    try:
        if suffix == ".txt":
            write_text_file(target, format_report(report) + "\n")
        elif suffix in {".html", ".htm"}:
            write_text_file(target, render_report_html(report))
        elif suffix == ".json":
            write_json_file(target, report)
        else:
            output_fn(
                f"Error: Unsupported export format '{suffix}'. "
                "Use .json, .txt, or .html."
            )
            return
    except OSError as exc:
        output_fn(f"Error exporting report: {exc}")
        return

    output_fn(
        f"Report exported to {target} "
        f"(Project: {report.project_name}, Total: INR {report.analysis.total_monthly_cost:,.2f})"
    )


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
