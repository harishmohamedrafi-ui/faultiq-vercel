import os
from pathlib import Path
from pydantic import BaseModel


def _load_dotenv_files() -> None:
    """Load key=value pairs from .env if present (without overriding existing env vars)."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[1] / ".env", here.parents[2] / ".env"):
        if not candidate.is_file():
            continue
        for raw_line in candidate.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and key not in os.environ:
                os.environ[key] = val


_load_dotenv_files()


class Settings(BaseModel):
    app_name: str = "FAULTIQ"
    database_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///./faultiq.db",
    )
    llm_provider: str = os.getenv("FAULTIQ_LLM_PROVIDER", "anthropic")
    llm_model: str = os.getenv("FAULTIQ_LLM_MODEL", "claude-sonnet-4-20250514")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    llm_timeout_seconds: float = float(os.getenv("FAULTIQ_LLM_TIMEOUT", "18"))
    executor_mode: str = os.getenv("FAULTIQ_EXECUTOR_MODE", "simulated")
    k8s_namespace: str = os.getenv("FAULTIQ_K8S_NAMESPACE", "faultiq-demo")
    slack_webhook_url: str = os.getenv("FAULTIQ_SLACK_WEBHOOK", "")
    telemetry_interval_seconds: float = float(os.getenv("FAULTIQ_TELEMETRY_INTERVAL", "2.0"))
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*",
    ]


settings = Settings()
