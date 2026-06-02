import threading
import time
from typing import Dict


_statuses: Dict[str, dict] = {}
_lock = threading.RLock()
_ttl_seconds = 10 * 60


def _prune_expired() -> None:
    now = time.time()
    expired = [
        request_id for request_id, status in _statuses.items()
        if now - status.get("updated_at", now) > _ttl_seconds
    ]
    for request_id in expired:
        _statuses.pop(request_id, None)


def mark_pending(request_id: str, user_id: str, session_id: str) -> None:
    with _lock:
        _prune_expired()
        now = time.time()
        _statuses[request_id] = {
            "status": "pending",
            "user_id": user_id,
            "session_id": session_id,
            "updated_at": now,
        }


def mark_ready(request_id: str, audio_url: str, rms_data: list) -> dict:
    with _lock:
        _prune_expired()
        existing = _statuses.get(request_id, {})
        payload = {
            "status": "ready",
            "tts_request_id": request_id,
            "audio_url": audio_url,
            "rms_data": rms_data,
            "user_id": existing.get("user_id", "test_user_1"),
            "session_id": existing.get("session_id", "default"),
            "updated_at": time.time(),
        }
        _statuses[request_id] = payload
        return payload.copy()


def mark_failed(request_id: str, message: str) -> dict:
    with _lock:
        _prune_expired()
        existing = _statuses.get(request_id, {})
        payload = {
            "status": "failed",
            "tts_request_id": request_id,
            "message": message,
            "user_id": existing.get("user_id", "test_user_1"),
            "session_id": existing.get("session_id", "default"),
            "updated_at": time.time(),
        }
        _statuses[request_id] = payload
        return payload.copy()


def get_status(request_id: str, user_id: str, session_id: str) -> dict:
    with _lock:
        _prune_expired()
        status = _statuses.get(request_id)
        if not status:
            return {"status": "missing", "tts_request_id": request_id}
        if status.get("user_id") != user_id or status.get("session_id") != session_id:
            return {"status": "forbidden", "tts_request_id": request_id}
        public_status = status.copy()
        public_status.pop("updated_at", None)
        return public_status
