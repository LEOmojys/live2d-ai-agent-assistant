from flask import Blueprint, request, jsonify
from app.services import memory_service
from app.services import session_memory_service
import config

memory_bp = Blueprint("memory", __name__)


def _clean_user_id(value: str | None) -> str:
    limit = int(config.REQUEST_LIMITS.get("max_user_id_chars", 80))
    text = (value or "test_user_1").strip()
    return (text or "test_user_1")[:limit]


def _clean_session_id(value: str | None) -> str:
    limit = int(config.REQUEST_LIMITS.get("max_session_id_chars", 80))
    text = (value or "default").strip()
    return (text or "default")[:limit]


@memory_bp.route("/get_memories", methods=["GET"])
def get_memories():
    user_id = _clean_user_id(request.args.get("user_id"))
    memories = memory_service.get_all_memories(user_id)
    return jsonify({"memories": memories})


@memory_bp.route("/forget_all", methods=["POST"])
def forget_all():
    data = request.json or {}
    user_id = _clean_user_id(data.get("user_id"))
    success = memory_service.forget_all(user_id)
    session_memory_service.clear_user(user_id)
    return jsonify({"success": success})


@memory_bp.route("/forget_specific", methods=["POST"])
def forget_specific():
    data = request.json or {}
    user_id = _clean_user_id(data.get("user_id"))
    memory_content = data.get("memory_content", "").strip()
    if not memory_content:
        return jsonify({"success": False, "message": "记忆内容不能为空"}), 400
    deleted = memory_service.forget_specific(user_id, memory_content)
    return jsonify({"success": True, "deleted_count": deleted})


@memory_bp.route("/memory_stats", methods=["GET"])
def memory_stats():
    user_id = _clean_user_id(request.args.get("user_id"))
    session_id = _clean_session_id(request.args.get("session_id"))
    long_term_count = len(memory_service.get_all_memories(user_id))
    return jsonify({
        "short_term": session_memory_service.get_stats(user_id, session_id),
        "long_term": {
            "user_id": user_id,
            "entries": long_term_count,
            "max_entries": config.MEM0_CONFIG.get("memory", {}).get("max_entries", 300),
        },
    })
