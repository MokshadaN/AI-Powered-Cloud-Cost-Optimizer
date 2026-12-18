import json
from collections.abc import Sequence
from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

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


class LLMClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        api_key = self.settings.require_api_key()
        self._client = OpenAI(
            api_key=api_key,
            base_url=self.settings.llm_base_url,
            timeout=self.settings.llm_timeout_seconds,
            max_retries=self.settings.llm_max_retries,
        )

    def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 3000,
    ) -> str:
        try:
            response: Any = self._client.chat.completions.create(
                model=self.settings.llm_model,
                messages=list(messages),
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content
            if not isinstance(content, str) or not content.strip():
                raise LLMClientError("The LLM returned an empty response.")
            return content.strip()
        except (APIConnectionError, APITimeoutError) as exc:
            raise LLMClientError(
                "Could not connect to the LLM provider. Check your network and LLM_BASE_URL."
            ) from exc
        except APIStatusError as exc:
            status = getattr(exc, "status_code", "unknown")
            raise LLMClientError(
                f"LLM provider returned HTTP {status}. Check your API key, model, and quota."
            ) from exc

    def complete_json(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 3000,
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
