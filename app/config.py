import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    gemini_base_url: str
    ai_timeout_s: float
    ai_max_retries: int
    rate_limit_per_min: int
    data_path: Path
    max_chat_chars: int = 8000
    max_chat_turns: int = 20

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key.strip())


def load_settings() -> Settings:
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    data = Path(os.environ.get("DATA_PATH", "data/Data_Lomba_3_1.csv"))
    return Settings(
        gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
        gemini_base_url=os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").rstrip("/"),
        ai_timeout_s=float(os.environ.get("AI_TIMEOUT_SECONDS", "45")),
        ai_max_retries=int(os.environ.get("AI_MAX_RETRIES", "2")),
        rate_limit_per_min=int(os.environ.get("RATE_LIMIT_PER_MINUTE", "20")),
        data_path=data if data.is_absolute() else ROOT / data,
    )
