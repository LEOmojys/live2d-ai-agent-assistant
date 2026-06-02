import threading
import time
from typing import Dict, List, Tuple

import config


Message = Dict[str, str]

_store: Dict[Tuple[str, str], List[Message]] = {}
_last_access: Dict[Tuple[str, str], float] = {}
_lock = threading.RLock()


def _key(user_id: str, session_id: str | None = None) -> Tuple[str, str]:
    normalized_user = user_id or "test_user_1"
    normalized_session = session_id or "default"
    return normalized_user, normalized_session


def _max_messages() -> int:
    max_turns = config.SHORT_TERM_MEMORY.get("max_turns", 12)
    return max(1, int(max_turns)) * 2


def _truncate(content: str) -> str:
    max_chars = int(config.SHORT_TERM_MEMORY.get("max_message_chars", 1200))
    text = (content or "").strip()
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}..."


def _prune_expired(now: float | None = None) -> None:
    current = now or time.time()
    ttl = int(config.SHORT_TERM_MEMORY.get("session_ttl_seconds", 24 * 60 * 60))
    expired = [key for key, touched_at in _last_access.items() if current - touched_at > ttl]
    for key in expired:
        _store.pop(key, None)
        _last_access.pop(key, None)


def get_recent_messages(user_id: str, session_id: str | None = None) -> List[Message]:
    key = _key(user_id, session_id)
    with _lock:
        _prune_expired()
        _last_access[key] = time.time()
        return [message.copy() for message in _store.get(key, [])]


def add_turn(
    user_message: str,
    assistant_message: str,
    user_id: str,
    session_id: str | None = None,
) -> None:
    key = _key(user_id, session_id)
    with _lock:
        _prune_expired()
        messages = _store.setdefault(key, [])
        messages.extend([
            {"role": "user", "content": _truncate(user_message)},
            {"role": "assistant", "content": _truncate(assistant_message)},
        ])
        max_messages = _max_messages()
        if len(messages) > max_messages:
            del messages[: len(messages) - max_messages]
        _last_access[key] = time.time()


def clear_session(user_id: str, session_id: str | None = None) -> None:
    key = _key(user_id, session_id)
    with _lock:
        _store.pop(key, None)
        _last_access.pop(key, None)


def clear_user(user_id: str) -> None:
    normalized_user = user_id or "test_user_1"
    with _lock:
        keys = [key for key in _store if key[0] == normalized_user]
        for key in keys:
            _store.pop(key, None)
            _last_access.pop(key, None)


def format_context(messages: List[Message]) -> str:
    if not messages:
        return ""
    lines = []
    for message in messages:
        role = "用户" if message.get("role") == "user" else "助手"
        content = message.get("content", "").strip()
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines)


def get_stats(user_id: str, session_id: str | None = None) -> dict:
    key = _key(user_id, session_id)
    with _lock:
        _prune_expired()
        messages = _store.get(key, [])
        return {
            "user_id": key[0],
            "session_id": key[1],
            "messages": len(messages),
            "turns": len(messages) // 2,
            "max_turns": int(config.SHORT_TERM_MEMORY.get("max_turns", 12)),
        }
