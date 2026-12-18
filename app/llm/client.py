import json
from collections.abc import Sequence
from typing import Any

import httpx

from app.config import Settings, get_settings


class LLMClientError(RuntimeError):
    pass


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if not cleaned.startswith("```"):
        return cleaned

    lines = cleaned.splitlines()
    if len(lines) >= 2 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return cleaned


def parse_json_response(raw_text: str) -> Any:
    cleaned = _strip_code_fence(raw_text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMClientError("The LLM did not return valid JSON.") from exc


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        error_data = response.json()
    except ValueError:
        return ""
    if not isinstance(error_data, dict):
        return ""
    err = error_data.get("error")
    if isinstance(err, dict):
        message = err.get("message")
        if isinstance(message, str) and message.strip():
            return f" ({message.strip()})"
    elif isinstance(err, str) and err.strip():
        return f" ({err.strip()})"
    return ""


class LLMClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.require_api_key()
        self._providers = self.settings.get_provider_chain()

    def _complete_with_provider(
        self,
        provider_name: str,
        api_key: str,
        base_url: str,
        model: str,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> str:
        endpoint = f"{base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        retryable_statuses = {429, 500, 502, 503, 504}
        attempts = self.settings.llm_max_retries + 1
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                    response = client.post(endpoint, json=payload, headers=headers)
            except (httpx.TimeoutException, httpx.HTTPError) as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    continue
                raise LLMClientError(
                    f"Could not connect to {provider_name} ({base_url}). "
                    "Check your network and endpoint configuration."
                ) from exc

            if response.status_code in retryable_statuses and attempt + 1 < attempts:
                continue

            if response.status_code >= 400:
                detail = _extract_error_detail(response)
                raise LLMClientError(
                    f"LLM provider '{provider_name}' returned HTTP {response.status_code}{detail}. "
                    "Check your API key, model, and quota."
                )

            try:
                body = response.json()
                content = body["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMClientError(
                    f"LLM provider '{provider_name}' returned an unexpected response payload."
                ) from exc

            if not isinstance(content, str) or not content.strip():
                raise LLMClientError(
                    f"LLM provider '{provider_name}' returned an empty response."
                )
            return content.strip()

        raise LLMClientError(
            f"Could not connect to {provider_name} ({base_url})."
        ) from last_error

    def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        errors: list[str] = []
        last_error: LLMClientError | None = None

        for provider_name, api_key, base_url, model in self._providers:
            try:
                return self._complete_with_provider(
                    provider_name,
                    api_key,
                    base_url,
                    model,
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            except LLMClientError as exc:
                last_error = exc
                errors.append(str(exc))

        if len(errors) > 1:
            raise LLMClientError("All configured LLM providers failed: " + " | ".join(errors)) from last_error
        assert last_error is not None
        raise last_error

    def complete_json(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        json_retries: int = 1,
    ) -> Any:
        conversation = list(messages)
        last_error: LLMClientError | None = None

        for attempt in range(json_retries + 1):
            raw = self.complete(
                conversation,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            try:
                return parse_json_response(raw)
            except LLMClientError as exc:
                last_error = exc
                if attempt < json_retries:
                    conversation.append({"role": "assistant", "content": raw})
                    conversation.append(
                        {
                            "role": "user",
                            "content": (
                                "Your previous output was not valid JSON. "
                                "Return only a raw valid JSON value with no markdown or extra text."
                            ),
                        }
                    )

        assert last_error is not None
        raise last_error
