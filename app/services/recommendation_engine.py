from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.llm.client import LLMClient, LLMClientError, parse_json_response
from app.llm.prompts import build_recommendation_messages
from app.services.cost_analyzer import (
    DEFAULT_BILLING_PATH,
    DEFAULT_PROFILE_PATH,
    CostAnalysisError,
    analyze_costs_from_files,
)
from app.utils.file_handler import write_json_file
from app.validators.schemas import (
    CostAnalysis,
    CostOptimizationReport,
    Recommendation,
)

DEFAULT_REPORT_PATH = Path("reports/cost_optimization_report.json")


class RecommendationError(RuntimeError):
    pass


def _unwrap_recommendations_payload(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and len(payload) == 1:
        sole_value = next(iter(payload.values()))
        if isinstance(sole_value, list):
            return sole_value
    raise ValueError("Recommendations output must be a JSON array of 6 to 10 objects.")


def validate_recommendations(payload: Any) -> list[Recommendation]:
    raw_items = _unwrap_recommendations_payload(payload)
    if not 6 <= len(raw_items) <= 10:
        raise ValueError(f"Expected 6 to 10 recommendations, got {len(raw_items)}.")
    return [Recommendation.model_validate(item) for item in raw_items]


def build_report_summary(
    analysis: CostAnalysis,
    recommendations: list[Recommendation],
) -> dict[str, Any]:
    total_potential_savings = round(
        sum(rec.potential_savings for rec in recommendations), 2
    )
    savings_percentage = (
        round((total_potential_savings / analysis.total_monthly_cost) * 100, 2)
        if analysis.total_monthly_cost > 0
        else 0.0
    )
    high_impact = sum(
        1
        for rec in recommendations
        if analysis.total_monthly_cost > 0
        and rec.potential_savings >= 0.10 * analysis.total_monthly_cost
    )
    return {
        "total_potential_savings": total_potential_savings,
        "savings_percentage": savings_percentage,
        "recommendations_count": len(recommendations),
        "high_impact_recommendations": high_impact,
        "savings_disclaimer": "Potential savings are estimates, not guaranteed reductions.",
    }


def generate_cost_optimization_report(
    profile_path: Path | str = DEFAULT_PROFILE_PATH,
    billing_path: Path | str = DEFAULT_BILLING_PATH,
    output_path: Path | str = DEFAULT_REPORT_PATH,
    client: LLMClient | None = None,
    *,
    max_validation_retries: int = 2,
) -> CostOptimizationReport:
    try:
        profile, records, analysis = analyze_costs_from_files(
            profile_path, billing_path
        )
    except CostAnalysisError as exc:
        raise RecommendationError(str(exc)) from exc

    try:
        llm_client = client or LLMClient()
    except ValueError as exc:
        raise RecommendationError(str(exc)) from exc

    conversation = build_recommendation_messages(profile, analysis, records)
    last_error: Exception | None = None

    for attempt in range(max_validation_retries + 1):
        try:
            raw_response = llm_client.complete(conversation)
        except LLMClientError as exc:
            raise RecommendationError(str(exc)) from exc

        try:
            payload = parse_json_response(raw_response)
            recommendations = validate_recommendations(payload)
            summary = build_report_summary(analysis, recommendations)
            report = CostOptimizationReport(
                project_name=profile.name,
                analysis=analysis,
                recommendations=recommendations,
                summary=summary,
            )
            write_json_file(output_path, report)
            return report
        except (LLMClientError, ValidationError, ValueError) as exc:
            last_error = exc
            if attempt < max_validation_retries:
                conversation.append({"role": "assistant", "content": raw_response})
                conversation.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous response failed validation: {exc}. "
                            "Aim for 8 recommendations (strictly between 6 and 10) "
                            "with potential_savings <= current_cost. Return only a valid raw JSON array."
                        ),
                    }
                )

    raise RecommendationError(
        f"Failed to generate valid cost optimization recommendations: {last_error}"
    ) from last_error
