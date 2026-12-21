from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.llm.client import LLMClient, LLMClientError, parse_json_response
from app.llm.prompts import build_billing_generation_messages
from app.utils.file_handler import read_json_file, write_json_file
from app.validators.schemas import BillingRecord, ProjectProfile

DEFAULT_PROFILE_PATH = Path("data/project_profile.json")
DEFAULT_BILLING_PATH = Path("data/mock_billing.json")

REQUIRED_CATEGORIES = ("Compute", "Database", "Storage", "Networking", "Monitoring")
SUPPORTED_BILLING_PROVIDERS = ("cloud-agnostic", "aws", "azure", "gcp")

CATEGORY_ALIASES: dict[str, tuple[str, ...]] = {
    "Compute": (
        "compute",
        "ec2",
        "vm",
        "azure vm",
        "app service",
        "azure functions",
        "compute engine",
        "cloud run",
        "cloud functions",
        "lambda",
        "functions",
        "container",
        "ecs",
        "eks",
        "aks",
        "gke",
        "kubernetes",
    ),
    "Database": (
        "database",
        "db",
        "rds",
        "azure sql",
        "cosmos",
        "cloud sql",
        "firestore",
        "postgres",
        "postgresql",
        "mysql",
        "mongo",
        "mongodb",
        "redis",
        "dynamodb",
        "sql",
    ),
    "Storage": (
        "storage",
        "s3",
        "blob",
        "blob storage",
        "azure files",
        "cloud storage",
        "bucket",
        "object storage",
        "efs",
        "disk",
        "volume",
        "backup",
    ),
    "Networking": (
        "networking",
        "network",
        "vpc",
        "vnet",
        "virtual network",
        "cdn",
        "cloudfront",
        "azure cdn",
        "cloud cdn",
        "load balancer",
        "load balancing",
        "alb",
        "elb",
        "dns",
        "route 53",
        "cloud dns",
        "gateway",
        "egress",
        "bandwidth",
        "proxy",
    ),
    "Monitoring": (
        "monitoring",
        "monitor",
        "azure monitor",
        "application insights",
        "cloud monitoring",
        "cloud logging",
        "logging",
        "logs",
        "cloudwatch",
        "metrics",
        "observability",
        "alert",
        "tracing",
        "telemetry",
    ),
}


class BillingGenerationError(RuntimeError):
    pass


def _infer_category(record: BillingRecord) -> str | None:
    text = f"{record.service} {record.usage_type} {record.desc}".lower()
    for category in REQUIRED_CATEGORIES:
        if record.service.strip().lower() == category.lower():
            return category
    for category, keywords in CATEGORY_ALIASES.items():
        if any(keyword in text for keyword in keywords):
            return category
    return None


def _unwrap_records_payload(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and len(payload) == 1:
        sole_value = next(iter(payload.values()))
        if isinstance(sole_value, list):
            return sole_value
    raise ValueError("Billing output must be a JSON array of 12 to 20 billing records.")


def validate_billing_records(payload: Any) -> list[BillingRecord]:
    raw_items = _unwrap_records_payload(payload)
    if not 12 <= len(raw_items) <= 20:
        raise ValueError(f"Expected 12 to 20 billing records, got {len(raw_items)}.")

    records = [BillingRecord.model_validate(item) for item in raw_items]

    if sum(record.cost_inr for record in records) <= 0:
        raise ValueError("Total generated billing cost must be greater than 0.")

    present_categories = {
        category
        for record in records
        if (category := _infer_category(record)) is not None
    }
    missing = [cat for cat in REQUIRED_CATEGORIES if cat not in present_categories]
    if missing:
        raise ValueError(
            f"Billing records must cover all required categories; missing: {', '.join(missing)}."
        )

    return records


def generate_mock_billing(
    profile_path: Path | str = DEFAULT_PROFILE_PATH,
    output_path: Path | str = DEFAULT_BILLING_PATH,
    client: LLMClient | None = None,
    *,
    billing_month: str = "2025-01",
    cloud_provider: str = "cloud-agnostic",
    max_validation_retries: int = 2,
) -> list[BillingRecord]:
    normalized_provider = cloud_provider.strip().lower()
    if normalized_provider not in SUPPORTED_BILLING_PROVIDERS:
        supported = ", ".join(SUPPORTED_BILLING_PROVIDERS)
        raise BillingGenerationError(
            f"Unsupported cloud provider '{cloud_provider}'. Choose from: {supported}."
        )

    try:
        profile_data = read_json_file(profile_path)
        profile = ProjectProfile.model_validate(profile_data)
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        raise BillingGenerationError(str(exc)) from exc

    try:
        llm_client = client or LLMClient()
    except ValueError as exc:
        raise BillingGenerationError(str(exc)) from exc

    conversation = build_billing_generation_messages(
        profile,
        billing_month=billing_month,
        cloud_provider=normalized_provider,
    )
    last_error: Exception | None = None

    for attempt in range(max_validation_retries + 1):
        try:
            raw_response = llm_client.complete(conversation)
        except LLMClientError as exc:
            raise BillingGenerationError(str(exc)) from exc

        try:
            payload = parse_json_response(raw_response)
            records = validate_billing_records(payload)
            write_json_file(output_path, [record.model_dump() for record in records])
            return records
        except (LLMClientError, ValidationError, ValueError) as exc:
            last_error = exc
            if attempt < max_validation_retries:
                conversation.append({"role": "assistant", "content": raw_response})
                conversation.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous response failed validation: {exc}. "
                            "Aim for 15 billing records (the count must be strictly between 12 and 20) "
                            "covering Compute, Database, Storage, Networking, and Monitoring. "
                            "Return only a valid raw JSON array."
                        ),
                    }
                )

    raise BillingGenerationError(
        f"Failed to generate valid billing records from the LLM response: {last_error}"
    ) from last_error
