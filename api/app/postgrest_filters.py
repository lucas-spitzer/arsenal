"""Build PostgREST filters without letting a value add another condition.

`in.()` splits on commas. `eq.` keeps reading until the value ends. A parenthesis
or comma inside either one can change which rows the request returns.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Collection

_EMAIL_BREAK = re.compile(r"[,()\s]")


class PostgrestFilterError(ValueError):
    """The value would change the filter instead of matching one field."""


def canonical_uuids(ids: list[str]) -> list[str]:
    return [_uuid(value) for value in ids]


def eq_uuid(value: str) -> str:
    return f"eq.{_uuid(value)}"


def in_uuids(ids: list[str]) -> str:
    if not ids:
        raise PostgrestFilterError("An id list needs at least one UUID.")
    return f"in.({','.join(canonical_uuids(ids))})"


def not_in_uuids(ids: list[str]) -> str:
    if not ids:
        raise PostgrestFilterError("An id list needs at least one UUID.")
    return f"not.in.({','.join(canonical_uuids(ids))})"


def eq_email(email: str) -> str:
    """One address. Commas, parentheses, and whitespace would start another filter."""
    local, separator, domain = email.partition("@")
    if (
        not separator
        or not local
        or "." not in domain
        or domain.startswith(".")
        or domain.endswith(".")
        or _EMAIL_BREAK.search(email)
    ):
        raise PostgrestFilterError("Email cannot change a PostgREST filter.")
    return f"eq.{email}"


def in_tokens(values: list[str], *, allowed: Collection[str]) -> str:
    """An `in.()` list whose members are an allowlist, not free text."""
    if not values or any(value not in allowed for value in values):
        raise PostgrestFilterError("Filter token is not in the allowlist.")
    return f"in.({','.join(values)})"


def _uuid(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise PostgrestFilterError("Filter id must be a UUID.") from exc
