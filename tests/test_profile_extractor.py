import json
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.llm.client import LLMClient, LLMClientError, parse_json_response
from app.services.profile_extractor import (
    ProfileExtractionError,
    extract_project_profile,
    save_project_description,
)
from app.utils.file_handler import read_json_file, read_text_file, write_json_file
from app.validators.schemas import ProjectProfile


class FakeLLMClient:
    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_save_project_description_writes_file(tmp_path: Path) -> None:
    target = tmp_path / "data" / "project_description.txt"
    saved = save_project_description("  Build a food delivery app.  ", target)
    assert saved == target
    assert target.read_text(encoding="utf-8") == "Build a food delivery app.\n"


def test_save_project_description_rejects_blank_input(tmp_path: Path) -> None:
    with pytest.raises(ProfileExtractionError):
        save_project_description("   \n\t ", tmp_path / "project_description.txt")


def test_extract_project_profile_writes_valid_json(tmp_path: Path) -> None:
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    save_project_description("Food delivery app with Node.js and PostgreSQL, budget 50000 INR.", desc_path)

    payload = {
        "name": "Food Delivery App",
        "budget_inr_per_month": 50000,
        "description": "A scalable food delivery platform.",
        "tech_stack": {"backend": "Node.js", "database": "PostgreSQL"},
        "non_functional_requirements": ["Scalability", "Cost efficiency"],
    }
    client = FakeLLMClient([f"```json\n{json.dumps(payload)}\n```"])

    profile = extract_project_profile(desc_path, profile_path, client=client)

    assert isinstance(profile, ProjectProfile)
    assert profile.name == "Food Delivery App"
    assert profile.budget_inr_per_month == 50000
    assert read_json_file(profile_path) == payload


def test_extract_project_profile_retries_on_invalid_json_then_succeeds(tmp_path: Path) -> None:
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    save_project_description("Simple analytics app, budget 3000 INR.", desc_path)

    valid_json = json.dumps(
        {
            "name": "Analytics App",
            "budget_inr_per_month": 3000,
            "description": "Simple analytics app.",
            "tech_stack": {"backend": "Python"},
            "non_functional_requirements": [],
        }
    )
    client = FakeLLMClient(["not valid json", valid_json])

    profile = extract_project_profile(desc_path, profile_path, client=client)

    assert profile.name == "Analytics App"
    assert len(client.calls) == 2


def test_extract_project_profile_fails_on_missing_description(tmp_path: Path) -> None:
    with pytest.raises(ProfileExtractionError):
        extract_project_profile(
            tmp_path / "missing.txt",
            tmp_path / "project_profile.json",
            client=FakeLLMClient([]),
        )


def test_extract_project_profile_fails_gracefully_on_invalid_llm_output(tmp_path: Path) -> None:
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    save_project_description("E-commerce tool.", desc_path)

    client = FakeLLMClient(
        ["{broken", '{"name": "Missing required fields"}', "still invalid"]
    )

    with pytest.raises(ProfileExtractionError):
        extract_project_profile(desc_path, profile_path, client=client)

    assert len(client.calls) == 3
    assert not profile_path.exists()


def test_extract_project_profile_propagates_llm_client_error(tmp_path: Path) -> None:
    desc_path = tmp_path / "project_description.txt"
    profile_path = tmp_path / "project_profile.json"
    save_project_description("E-commerce tool.", desc_path)

    client = FakeLLMClient([LLMClientError("HTTP 401 unauthorized")])

    with pytest.raises(ProfileExtractionError, match="HTTP 401"):
        extract_project_profile(desc_path, profile_path, client=client)


def test_llm_client_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    settings = Settings(
        _env_file=None,
        LLM_API_KEY="",
        GEMINI_API_KEY="",
        GROQ_API_KEY="",
    )
    with pytest.raises(ValueError, match="LLM API key is missing"):
        LLMClient(settings=settings)


def test_llm_client_formats_http_error_string(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_post(*args: object, **kwargs: object) -> httpx.Response:
        return httpx.Response(
            402,
            json={"error": "Purchase pre-paid credits to continue."},
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    settings = Settings(_env_file=None, LLM_API_KEY="test-key", LLM_MAX_RETRIES=0)
    client = LLMClient(settings=settings)

    with pytest.raises(LLMClientError, match="HTTP 402.*Purchase pre-paid credits"):
        client.complete([{"role": "user", "content": "hi"}])


def test_llm_client_falls_back_from_gemini_to_groq(monkeypatch: pytest.MonkeyPatch) -> None:
    called_urls: list[str] = []

    def fake_post(self: httpx.Client, url: str, **kwargs: object) -> httpx.Response:
        called_urls.append(url)
        if "generativelanguage.googleapis.com" in url:
            return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    settings = Settings(
        _env_file=None,
        GEMINI_API_KEY="gem-key",
        GROQ_API_KEY="groq-key",
        LLM_MAX_RETRIES=0,
    )
    client = LLMClient(settings=settings)

    result = client.complete([{"role": "user", "content": "hi"}])

    assert result == '{"ok": true}'
    assert len(called_urls) == 2
    assert "generativelanguage.googleapis.com" in called_urls[0]
    assert "api.groq.com" in called_urls[1]


def test_parse_json_response_rejects_non_json() -> None:
    with pytest.raises(LLMClientError):
        parse_json_response("plain text response")


def test_file_handler_errors_and_roundtrip(tmp_path: Path) -> None:
    missing = tmp_path / "missing.txt"
    with pytest.raises(FileNotFoundError):
        read_text_file(missing)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{bad", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        read_json_file(bad_json)

    good_json = tmp_path / "good.json"
    write_json_file(good_json, {"ok": True})
    assert read_json_file(good_json) == {"ok": True}
