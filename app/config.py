from functools import lru_cache
import os


class Settings:
    """Environment-backed service settings."""

    def __init__(self) -> None:
        self.llm_api_key = os.getenv("LLM_API_KEY", "").strip()
        self.llm_base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.llm_model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.chat_api_key = os.getenv("CHAT_API_KEY", "dev-chat-key")
        self.rate_limit_requests = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))
        self.rate_limit_window_seconds = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        self.retry_attempts = int(os.getenv("LLM_RETRY_ATTEMPTS", "2"))

    @property
    def mock_mode(self) -> bool:
        return not self.llm_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
