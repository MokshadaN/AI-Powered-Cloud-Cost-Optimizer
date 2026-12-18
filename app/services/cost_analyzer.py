from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from app.utils.file_handler import read_json_file
from app.validators.schemas import BillingRecord, CostAnalysis, ProjectProfile

DEFAULT_PROFILE_PATH = Path("data/project_profile.json")
DEFAULT_BILLING_PATH = Path("data/mock_billing.json")


class CostAnalysisError(RuntimeError):
    pass


def analyze_costs(
    profile: ProjectProfile,
    records: Sequence[BillingRecord],
    *,
    high_cost_threshold_ratio: float = 0.20,
) -> CostAnalysis:
    if not records:
        raise CostAnalysisError("Billing records cannot be empty.")

    totals: dict[str, float] = {}
    for record in records:
        totals[record.service] = round(totals.get(record.service, 0.0) + record.cost_inr, 2)

    service_costs = dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))
    total_monthly_cost = round(sum(service_costs.values()), 2)
    budget = round(float(profile.budget_inr_per_month), 2)
    budget_variance = round(total_monthly_cost - budget, 2)
    is_over_budget = budget_variance > 0

    high_cost_services: dict[str, float] = {}
    if total_monthly_cost > 0:
        threshold = total_monthly_cost * high_cost_threshold_ratio
        high_cost_services = {
            service: cost
            for service, cost in service_costs.items()
            if cost >= threshold
        }
        if not high_cost_services:
            top_service, top_cost = next(iter(service_costs.items()))
            high_cost_services = {top_service: top_cost}

    return CostAnalysis(
        total_monthly_cost=total_monthly_cost,
        budget=budget,
        budget_variance=budget_variance,
        service_costs=service_costs,
        high_cost_services=high_cost_services,
        is_over_budget=is_over_budget,
    )


def analyze_costs_from_files(
    profile_path: Path | str = DEFAULT_PROFILE_PATH,
    billing_path: Path | str = DEFAULT_BILLING_PATH,
    *,
    high_cost_threshold_ratio: float = 0.20,
) -> tuple[ProjectProfile, list[BillingRecord], CostAnalysis]:
    try:
        profile = ProjectProfile.model_validate(read_json_file(profile_path))
        raw_billing = read_json_file(billing_path)
        if not isinstance(raw_billing, list):
            raise ValueError("Billing file must contain a JSON array of records.")
        records = [BillingRecord.model_validate(item) for item in raw_billing]
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        raise CostAnalysisError(str(exc)) from exc

    analysis = analyze_costs(
        profile,
        records,
        high_cost_threshold_ratio=high_cost_threshold_ratio,
    )
    return profile, records, analysis
