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
        default="meta-llama/Meta-Llama-3-8B-Instruct",
        alias="LLM_MODEL",
    )
    llm_timeout_seconds: float = Field(default=60.0, gt=0, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, ge=0, le=5, alias="LLM_MAX_RETRIES")

    def require_api_key(self) -> str:
        key = self.llm_api_key.get_secret_value().strip()
        if not key:
            raise ValueError(
                "LLM API key is missing. Add LLM_API_KEY to your .env file."
            )
        return key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
