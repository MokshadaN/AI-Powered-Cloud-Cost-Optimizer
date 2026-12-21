import json
from collections.abc import Sequence

from app.validators.schemas import BillingRecord, CostAnalysis, ProjectProfile

PROFILE_SYSTEM_PROMPT = """You extract structured cloud project requirements from plain-English descriptions.
Return only a single valid JSON object with no markdown fences, no commentary, and no extra fields.

Required JSON schema:
{
  "name": "string, concise project name",
  "budget_inr_per_month": 0,
  "description": "string, concise summary of the project",
  "tech_stack": {
    "role": "technology"
  },
  "non_functional_requirements": ["string"]
}

Rules:
- budget_inr_per_month must be a non-negative integer in INR. Use 0 if no budget is mentioned.
- tech_stack keys and values must be non-empty strings describing the technologies mentioned.
- non_functional_requirements must be an array of strings (use [] if none are mentioned).
- Output raw JSON only."""

BILLING_SYSTEM_PROMPT = """You generate realistic, cloud-agnostic synthetic monthly cloud billing records in INR for a software project.
Return only a single valid JSON array of 12 to 20 objects with no markdown fences, no commentary, and no extra fields.

Each object must match this exact schema:
{
  "month": "YYYY-MM",
  "service": "Compute | Database | Storage | Networking | Monitoring",
  "resource_id": "string, unique resource identifier",
  "region": "string, e.g. ap-south-1 or india-west",
  "usage_type": "string, e.g. on-demand, managed-db, object-storage, egress, metrics",
  "usage_quantity": 0.0,
  "unit": "string, e.g. hours, GB, requests",
  "cost_inr": 0.0,
  "desc": "string, specific resource description tied to the project tech stack"
}

Rules:
- Output between 12 and 20 billing records (aim for 15 records so the count stays safely within range).
- Every one of these 5 service categories must appear at least once: Compute, Database, Storage, Networking, Monitoring.
- Tailor resources and descriptions to the project's tech_stack and non_functional_requirements.
- Keep pricing realistic in INR and aligned with the project's monthly budget (total across all records should be plausible relative to budget_inr_per_month).
- Use the same YYYY-MM billing month across records (for example 2025-01).
- Output raw JSON array only."""

RECOMMENDATION_SYSTEM_PROMPT = """You are a multi-cloud FinOps engineer generating practical cloud cost optimization recommendations.
Return only a single valid JSON array of 6 to 10 objects with no markdown fences, no commentary, and no extra fields.

Each object must match this exact schema:
{
  "title": "string",
  "service": "string, matching a service from the cost analysis",
  "current_cost": 0.0,
  "potential_savings": 0.0,
  "recommendation_type": "right_sizing | free_tier | open_source | optimization | alternative_provider | architecture",
  "description": "string",
  "implementation_effort": "low | medium | high",
  "risk_level": "low | medium | high",
  "steps": ["string"],
  "cloud_providers": ["AWS | Azure | GCP | Open Source"]
}

Rules:
- Output between 6 and 10 recommendations (aim for 8 recommendations).
- Cover multiple recommendation types including right_sizing, free_tier, open_source, optimization, alternative_provider, and architecture.
- Consider AWS, Azure, GCP, and open-source/free-tier alternatives.
- potential_savings must never exceed current_cost, and both must be non-negative numbers.
- implementation_effort and risk_level must be lowercase: "low", "medium", or "high".
- steps and cloud_providers must each contain at least one non-empty string.
- Treat potential_savings as realistic estimates, never guaranteed savings.
- Output raw JSON array only."""


def build_profile_extraction_messages(project_description: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": PROFILE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Extract the project profile from the following description:\n\n"
                f"{project_description.strip()}"
            ),
        },
    ]


PROVIDER_BILLING_GUIDANCE: dict[str, str] = {
    "cloud-agnostic": (
        "Use cloud-agnostic service names (Compute, Database, Storage, Networking, Monitoring) "
        "and vendor-neutral regions such as india-west or ap-south-1."
    ),
    "aws": (
        "Use AWS services (such as EC2, Lambda, RDS, S3, CloudFront, ALB, CloudWatch) "
        "and AWS regions such as ap-south-1 while covering Compute, Database, Storage, Networking, and Monitoring."
    ),
    "azure": (
        "Use Microsoft Azure services (such as Azure VM, Azure App Service, Azure Database for PostgreSQL, "
        "Azure Blob Storage, Azure Load Balancer, Azure Monitor) and Azure regions such as centralindia "
        "while covering Compute, Database, Storage, Networking, and Monitoring."
    ),
    "gcp": (
        "Use Google Cloud services (such as Compute Engine, Cloud Run, Cloud SQL, Cloud Storage, "
        "Cloud Load Balancing, Cloud CDN, Cloud Monitoring) and GCP regions such as asia-south1 "
        "while covering Compute, Database, Storage, Networking, and Monitoring."
    ),
}


def build_billing_generation_messages(
    profile: ProjectProfile,
    *,
    billing_month: str = "2025-01",
    cloud_provider: str = "cloud-agnostic",
) -> list[dict[str, str]]:
    profile_json = json.dumps(profile.model_dump(), indent=2, ensure_ascii=False)
    guidance = PROVIDER_BILLING_GUIDANCE.get(
        cloud_provider.strip().lower(),
        PROVIDER_BILLING_GUIDANCE["cloud-agnostic"],
    )
    return [
        {"role": "system", "content": BILLING_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Generate 15 synthetic cloud billing records (strictly 12 to 20) for month {billing_month} "
                f"(target mode: {cloud_provider}). {guidance}\n\n"
                f"Project profile:\n{profile_json}"
            ),
        },
    ]


def build_recommendation_messages(
    profile: ProjectProfile,
    analysis: CostAnalysis,
    records: Sequence[BillingRecord],
) -> list[dict[str, str]]:
    context = {
        "project_profile": profile.model_dump(),
        "cost_analysis": analysis.model_dump(),
        "billing_records": [record.model_dump() for record in records],
    }
    context_json = json.dumps(context, indent=2, ensure_ascii=False)
    return [
        {"role": "system", "content": RECOMMENDATION_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Generate 6 to 10 actionable multi-cloud cost optimization recommendations "
                f"for the following project, cost analysis, and billing records:\n\n{context_json}"
            ),
        },
    ]
