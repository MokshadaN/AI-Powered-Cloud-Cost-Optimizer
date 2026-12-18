from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProjectProfile(StrictModel):
    name: str = Field(min_length=1)
    budget_inr_per_month: int = Field(ge=0)
    description: str = Field(min_length=1)
    tech_stack: dict[str, str] = Field(default_factory=dict)
    non_functional_requirements: list[str] = Field(default_factory=list)

    @field_validator("tech_stack")
    @classmethod
    def validate_tech_stack(cls, value: dict[str, str]) -> dict[str, str]:
        if any(not key.strip() or not item.strip() for key, item in value.items()):
            raise ValueError("tech_stack keys and values must not be blank")
        return value


class BillingRecord(StrictModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    service: str = Field(min_length=1)
    resource_id: str = Field(min_length=1)
    region: str = Field(min_length=1)
    usage_type: str = Field(min_length=1)
    usage_quantity: float = Field(ge=0)
    unit: str = Field(min_length=1)
    cost_inr: float = Field(ge=0)
    desc: str = Field(min_length=1)


class Recommendation(StrictModel):
    title: str = Field(min_length=1)
    service: str = Field(min_length=1)
    current_cost: float = Field(ge=0)
    potential_savings: float = Field(ge=0)
    recommendation_type: str = Field(min_length=1)
    description: str = Field(min_length=1)
    implementation_effort: Literal["low", "medium", "high"]
    risk_level: Literal["low", "medium", "high"]
    steps: list[str] = Field(min_length=1)
    cloud_providers: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def savings_not_above_current_cost(self) -> "Recommendation":
        if self.potential_savings > self.current_cost:
            raise ValueError("potential_savings cannot exceed current_cost")
        return self


class CostAnalysis(StrictModel):
    total_monthly_cost: float = Field(ge=0)
    budget: float = Field(ge=0)
    budget_variance: float
    service_costs: dict[str, float]
    high_cost_services: dict[str, float]
    is_over_budget: bool

    @model_validator(mode="after")
    def check_variance_and_status(self) -> "CostAnalysis":
        expected_variance = self.total_monthly_cost - self.budget
        if abs(self.budget_variance - expected_variance) > 0.01:
            raise ValueError("budget_variance must equal total_monthly_cost - budget")
        if self.is_over_budget != (expected_variance > 0):
            raise ValueError("is_over_budget does not match the calculated variance")
        if abs(sum(self.service_costs.values()) - self.total_monthly_cost) > 0.01:
            raise ValueError("service_costs must sum to total_monthly_cost")
        return self


class CostOptimizationReport(StrictModel):
    project_name: str = Field(min_length=1)
    analysis: CostAnalysis
    recommendations: list[Recommendation] = Field(min_length=6, max_length=10)
    summary: dict[str, Any] = Field(default_factory=dict)
