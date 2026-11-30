from typing import Any


class DuplicateJSONKeyError(ValueError):
    """Una clave aparece más de una vez en el mismo objeto JSON."""


def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJSONKeyError(f"clave JSON duplicada: {key}")
        result[key] = value
    return result
