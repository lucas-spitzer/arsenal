import pytest

from app.config import get_settings
from app.services.leaderboard_cache import clear_leaderboard_cache


@pytest.fixture(autouse=True)
def clear_settings_cache() -> None:
    get_settings.cache_clear()
    clear_leaderboard_cache()
    yield
    get_settings.cache_clear()
    clear_leaderboard_cache()
