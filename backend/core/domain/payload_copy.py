"""Copy ordinary payload containers without dispatching on every scalar."""
from copy import deepcopy
from types import NoneType
from typing import Any

class _GeneralCopyNeeded(Exception):
    pass


def copy_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Isolate payloads and preserve references shared within the original graph.

    Custom types and unusually deep containers keep the standard deepcopy
    protocol, including custom copy hooks and their exceptions.
    """
    try:
        return _copy_plain(payload, {}, 0)
    except _GeneralCopyNeeded:
        return deepcopy(payload)


def _copy_plain(value: Any, memo: dict[int, Any], depth: int) -> Any:
    kind = type(value)
    if _is_atomic(kind):
        return value
    if depth >= 32 or (kind is not dict and kind is not list):
        raise _GeneralCopyNeeded
    identity = id(value)
    if identity in memo:
        return memo[identity]
    if kind is list:
        items: list[Any] = []
        memo[identity] = items
        for item in value:
            items.append(_copy_plain(item, memo, depth + 1))
        return items
    result: dict[Any, Any] = {}
    memo[identity] = result
    for key, item in value.items():
        if not _is_atomic(type(key)):
            raise _GeneralCopyNeeded
        result[key] = _copy_plain(item, memo, depth + 1)
    return result


def _is_atomic(kind: type) -> bool:
    return (
        kind is str or kind is int or kind is float or kind is bool
        or kind is NoneType or kind is bytes
    )
