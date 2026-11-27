import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import analytics as A  # noqa: E402
from app.config import Settings  # noqa: E402


@pytest.fixture(scope="session")
def bundle():
    return A.build_bundle(ROOT / "data" / "Data_Lomba_3_1.csv")


@pytest.fixture
def settings():
    return Settings(gemini_api_key="test-key", gemini_model="gemini-test", gemini_base_url="https://gemini.invalid",
                    ai_timeout_s=5, ai_max_retries=2, rate_limit_per_min=1000, data_path=ROOT / "data" / "Data_Lomba_3_1.csv")


@pytest.fixture
def no_key(settings):
    return replace(settings, gemini_api_key="")


async def no_sleep(_):
    return None
