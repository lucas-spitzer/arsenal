from app.services.leaderboard_cache import (
    clear_leaderboard_cache,
    invalidate_leaderboard_cache,
    leaderboard_generation,
    read_leaderboard_cache,
    write_leaderboard_cache,
)


def test_leaderboard_cache_ignores_a_stale_write() -> None:
    clear_leaderboard_cache()
    generation = leaderboard_generation("ws-1")
    invalidate_leaderboard_cache("ws-1")
    write_leaderboard_cache("ws-1", generation, ["stale"])
    assert read_leaderboard_cache("ws-1") is None

    current = leaderboard_generation("ws-1")
    write_leaderboard_cache("ws-1", current, ["fresh"])
    assert read_leaderboard_cache("ws-1") == ["fresh"]
    invalidate_leaderboard_cache("ws-1")
    assert read_leaderboard_cache("ws-1") is None
