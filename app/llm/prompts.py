import json

from app.validators.schemas import ProjectProfile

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
- Output between 12 and 20 billing records.
- Every one of these 5 service categories must appear at least once: Compute, Database, Storage, Networking, Monitoring.
- Tailor resources and descriptions to the project's tech_stack and non_functional_requirements.
- Keep pricing realistic in INR and aligned with the project's monthly budget (total across all records should be plausible relative to budget_inr_per_month).
- Use the same YYYY-MM billing month across records (for example 2025-01).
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


def build_billing_generation_messages(
    profile: ProjectProfile,
    *,
    billing_month: str = "2025-01",
) -> list[dict[str, str]]:
    profile_json = json.dumps(profile.model_dump(), indent=2, ensure_ascii=False)
    return [
        {"role": "system", "content": BILLING_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Generate 12 to 20 synthetic cloud billing records for month {billing_month} "
                f"based on this project profile:\n\n{profile_json}"
            ),
        },
    ]
