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
