"""Training phase. I is the material already in the workspace. II is the current part."""

from typing import Any, Literal

Phase = Literal["I", "II"]
PHASES: tuple[Phase, ...] = ("I", "II")


def normalize_phase(value: Any) -> Phase | None:
    """Return I or II, or None when the caller did not choose a phase."""
    if value in PHASES:
        return value
    return None


def phase_filter(phase: str | None) -> dict[str, str]:
    """PostgREST filter for one phase. Empty when the list should stay unscoped."""
    chosen = normalize_phase(phase)
    if chosen is None:
        return {}
    return {"phase": f"eq.{chosen}"}


def phase_value(row: dict[str, Any] | None, *, default: Phase = "I") -> Phase:
    """Phase stored on a parent row. Missing or unknown values stay on Phase I."""
    if not row:
        return default
    chosen = normalize_phase(row.get("phase"))
    return chosen if chosen is not None else default


def with_phase(payload: dict[str, Any], phase: str | None) -> dict[str, Any]:
    """Copy a chosen phase onto a write. An empty choice leaves the column default."""
    chosen = normalize_phase(phase)
    if chosen is None:
        return payload
    return {**payload, "phase": chosen}
