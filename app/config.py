from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_key: SecretStr = Field(default=SecretStr(""), alias="LLM_API_KEY")
    llm_base_url: str = Field(
        default="https://router.huggingface.co/v1",
        alias="LLM_BASE_URL",
    )
    llm_model: str = Field(
        default="meta-llama/Llama-3.1-8B-Instruct",
        alias="LLM_MODEL",
    )

    gemini_api_key: SecretStr = Field(default=SecretStr(""), alias="GEMINI_API_KEY")
    gemini_base_url: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta/openai",
        alias="GEMINI_BASE_URL",
    )
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        alias="GEMINI_MODEL",
    )

    groq_api_key: SecretStr = Field(default=SecretStr(""), alias="GROQ_API_KEY")
    groq_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        alias="GROQ_BASE_URL",
    )
    groq_model: str = Field(
        default="openai/gpt-oss-120b",
        alias="GROQ_MODEL",
    )

    llm_timeout_seconds: float = Field(default=60.0, gt=0, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, ge=0, le=5, alias="LLM_MAX_RETRIES")

    def get_provider_chain(self) -> list[tuple[str, str, str, str]]:
        providers: list[tuple[str, str, str, str]] = []
        gemini_key = self.gemini_api_key.get_secret_value().strip()
        groq_key = self.groq_api_key.get_secret_value().strip()
        generic_key = self.llm_api_key.get_secret_value().strip()

        if gemini_key:
            providers.append(
                ("gemini", gemini_key, self.gemini_base_url, self.gemini_model)
            )
        if groq_key:
            providers.append(
                ("groq", groq_key, self.groq_base_url, self.groq_model)
            )
        if not providers and generic_key:
            providers.append(
                ("primary", generic_key, self.llm_base_url, self.llm_model)
            )
        return providers

    def require_api_key(self) -> str:
        providers = self.get_provider_chain()
        if not providers:
            raise ValueError(
                "LLM API key is missing. Add GEMINI_API_KEY, GROQ_API_KEY, or LLM_API_KEY to your .env file."
            )
        return providers[0][1]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
