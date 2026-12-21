from pathlib import Path

from pydantic import ValidationError

from app.llm.client import LLMClient, LLMClientError, parse_json_response
from app.llm.prompts import build_profile_extraction_messages
from app.utils.file_handler import read_text_file, write_json_file, write_text_file
from app.validators.schemas import ProjectProfile

DEFAULT_DESCRIPTION_PATH = Path("data/project_description.txt")
DEFAULT_PROFILE_PATH = Path("data/project_profile.json")


class ProfileExtractionError(RuntimeError):
    pass


def save_project_description(
    description: str,
    output_path: Path | str = DEFAULT_DESCRIPTION_PATH,
) -> Path:
    cleaned = description.strip()
    if not cleaned:
        raise ProfileExtractionError("Project description cannot be empty.")
    return write_text_file(output_path, cleaned + "\n")


def extract_project_profile(
    description_path: Path | str = DEFAULT_DESCRIPTION_PATH,
    output_path: Path | str = DEFAULT_PROFILE_PATH,
    client: LLMClient | None = None,
    *,
    max_validation_retries: int = 2,
) -> ProjectProfile:
    try:
        description = read_text_file(description_path)
    except (FileNotFoundError, ValueError) as exc:
        raise ProfileExtractionError(str(exc)) from exc

    try:
        llm_client = client or LLMClient()
    except ValueError as exc:
        raise ProfileExtractionError(str(exc)) from exc

    conversation = build_profile_extraction_messages(description)
    last_error: Exception | None = None

    for attempt in range(max_validation_retries + 1):
        try:
            raw_response = llm_client.complete(conversation)
        except LLMClientError as exc:
            raise ProfileExtractionError(str(exc)) from exc

        try:
            payload = parse_json_response(raw_response)
            profile = ProjectProfile.model_validate(payload)
            write_json_file(output_path, profile)
            return profile
        except (LLMClientError, ValidationError) as exc:
            last_error = exc
            if attempt < max_validation_retries:
                conversation.append({"role": "assistant", "content": raw_response})
                conversation.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous response failed validation: {exc}. "
                            "Return only a valid raw JSON object matching the exact schema."
                        ),
                    }
                )

    raise ProfileExtractionError(
        f"Failed to extract a valid project profile from the LLM response: {last_error}"
    ) from last_error
