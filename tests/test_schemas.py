import pytest
from pydantic import ValidationError

from app.validators.schemas import (
    BillingRecord,
    CostAnalysis,
    ProjectProfile,
    Recommendation,
)


def test_project_profile_accepts_expected_shape() -> None:
    profile = ProjectProfile.model_validate(
        {
            "name": "Food Delivery App",
            "budget_inr_per_month": 50000,
            "description": "Food delivery platform",
            "tech_stack": {"backend": "Node.js", "database": "PostgreSQL"},
            "non_functional_requirements": ["Scalability"],
        }
    )
    assert profile.budget_inr_per_month == 50000


def test_billing_record_rejects_invalid_month() -> None:
    with pytest.raises(ValidationError):
        BillingRecord.model_validate(
            {
                "month": "2025-13",
                "service": "Compute",
                "resource_id": "compute-1",
                "region": "ap-south-1",
                "usage_type": "on-demand",
                "usage_quantity": 24,
                "unit": "hours",
                "cost_inr": 100,
                "desc": "Backend server",
            }
        )


def test_cost_analysis_checks_arithmetic() -> None:
    result = CostAnalysis.model_validate(
        {
            "total_monthly_cost": 1200,
            "budget": 1000,
            "budget_variance": 200,
            "service_costs": {"Compute": 900, "Storage": 300},
            "high_cost_services": {"Compute": 900},
            "is_over_budget": True,
        }
    )
    assert result.is_over_budget is True


def test_recommendation_rejects_savings_above_current_cost() -> None:
    with pytest.raises(ValidationError):
        Recommendation.model_validate(
            {
                "title": "Right-size compute",
                "service": "Compute",
                "current_cost": 100,
                "potential_savings": 150,
                "recommendation_type": "right_sizing",
                "description": "Reduce oversized compute capacity.",
                "implementation_effort": "low",
                "risk_level": "low",
                "steps": ["Review utilization", "Resize instance"],
                "cloud_providers": ["AWS", "Azure", "GCP"],
            }
        )
