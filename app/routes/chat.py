from flask import Blueprint, request, jsonify
from app.services import memory_service
from app.services import session_memory_service
from app.services import tts_service
from app.services import tts_status_service
from app.services import agent_service
from app.services import llm_client
import uuid

chat_bp = Blueprint("chat", __name__)


def _room_name(user_id: str, session_id: str) -> str:
    return f"user:{user_id}:session:{session_id}"


def _clean_identifier(value: str, fallback: str, max_chars: int) -> str:
    text = (value or fallback).strip()
    if not text:
        return fallback
    return text[:max_chars]


def _extract_request_context(data: dict) -> tuple[str, str, str, tuple | None]:
    import config

    limits = config.REQUEST_LIMITS
    message = (data.get("message") or "").strip()
    if not message:
        return "", "", "", (jsonify({"error": "消息不能为空"}), 400)
    if len(message) > int(limits.get("max_message_chars", 4000)):
        return "", "", "", (jsonify({"error": "消息过长，请缩短后再发送"}), 400)

    user_id = _clean_identifier(
        data.get("user_id"),
        "test_user_1",
        int(limits.get("max_user_id_chars", 80)),
    )
    session_id = _clean_identifier(
        data.get("session_id"),
        "default",
        int(limits.get("max_session_id_chars", 80)),
    )
    return message, user_id, session_id, None


def _handle_command(message: str, user_id: str, session_id: str) -> str | None:
    if message == "忘记所有记忆":
        ok = memory_service.forget_all(user_id)
        session_memory_service.clear_user(user_id)
        return "✅ 已成功忘记所有记忆，现在我是一个全新的AI助手！" if ok else "❌ 忘记记忆失败，请稍后再试"
    if message == "忘记本轮对话":
        session_memory_service.clear_session(user_id, session_id)
        return "✅ 已清空本轮短期记忆，我们可以重新开始聊。"
    if message.startswith("忘记记忆:"):
        target = message.replace("忘记记忆:", "").strip()
        count = memory_service.forget_specific(user_id, target)
        return f"✅ 已成功忘记与'{target}'相关的{count}条记忆" if count > 0 else f"❌ 未找到与'{target}'相关的记忆"
    return None


def _promote_memory_bg(user_msg: str, assistant_msg: str, user_id: str, session_id: str, socketio):
    try:
        stored = memory_service.promote_exchange_to_long_term(user_msg, assistant_msg, user_id)
        if stored and socketio:
            socketio.emit("memory_updated", {"user_id": user_id}, room=_room_name(user_id, session_id))
        memory_service.maybe_summarize(user_id, llm_client.chat_deepseek)
    except Exception as e:
        print(f"⚠️  后台记忆晋升失败：{str(e)}")


def _generate_tts_bg(
    tts_request_id: str,
    audio_path: str,
    filename: str,
    response_text: str,
    user_id: str,
    session_id: str,
    socketio,
):
    try:
        tts_service.infer(response_text, audio_path)
        rms_data = tts_service.calculate_rms(audio_path)
        audio_url = f"/static/audio/{filename}"
        print(f"✅ 语音合成+RMS计算成功：{filename}（{len(rms_data)}帧）")
        payload = tts_status_service.mark_ready(tts_request_id, audio_url, rms_data)
        room = _room_name(user_id, session_id)
        print(f"ℹ️ 发送 audio_ready：room={room}, request_id={tts_request_id}")
        if socketio:
            socketio.emit(
                "audio_ready",
                payload,
                to=room,
            )
    except Exception as e:
        print(f"❌ 后台语音合成失败：{str(e)}")
        payload = tts_status_service.mark_failed(tts_request_id, "语音合成失败，请稍后再试")
        room = _room_name(user_id, session_id)
        print(f"ℹ️ 发送 audio_failed：room={room}, request_id={tts_request_id}")
        if socketio:
            socketio.emit(
                "audio_failed",
                payload,
                to=room,
            )


@chat_bp.route("/tts_status/<request_id>", methods=["GET"])
def tts_status(request_id: str):
    data_user = request.args.get("user_id")
    data_session = request.args.get("session_id")
    user_id = _clean_identifier(data_user, "test_user_1", 80)
    session_id = _clean_identifier(data_session, "default", 80)
    result = tts_status_service.get_status(request_id, user_id, session_id)
    status_code = 403 if result.get("status") == "forbidden" else 200
    return jsonify(result), status_code


@chat_bp.route("/chat", methods=["POST"])
def chat():
    try:
        data = request.json or {}
        message, user_id, session_id, error_response = _extract_request_context(data)
        if error_response is not None:
            return error_response

        cmd_result = _handle_command(message, user_id, session_id)
        if cmd_result is not None:
            return jsonify({"response": cmd_result, "audio_url": None, "rms_data": [], "tts_pending": False})

        recent_messages = session_memory_service.get_recent_messages(user_id, session_id)
        short_term_context = session_memory_service.format_context(recent_messages)
        ai_persona_context = memory_service.retrieve_ai_persona_context(user_id)
        long_term_context = memory_service.retrieve_long_term_context(message, user_id)
        has_any_long_term_memory = bool(memory_service.get_all_memories(user_id))

        assistant_response = agent_service.run_agent(
            message,
            user_id=user_id,
            session_id=session_id,
            short_term_context=short_term_context,
            long_term_context=long_term_context,
            ai_persona_context=ai_persona_context,
            has_any_long_term_memory=has_any_long_term_memory,
        )[0]
        assistant_response = assistant_response.strip()
        session_memory_service.add_turn(message, assistant_response, user_id, session_id)

        executor = tts_service.get_executor()
        from flask import current_app
        socketio = current_app.extensions.get("socketio")
        executor.submit(_promote_memory_bg, message, assistant_response, user_id, session_id, socketio)

        audio_url = None
        rms_data = []
        tts_pending = False
        tts_request_id = None
        if tts_service.is_available():
            tts_request_id = uuid.uuid4().hex
            tts_status_service.mark_pending(tts_request_id, user_id, session_id)
            audio_path, filename = tts_service.generate_audio_path()
            executor.submit(
                _generate_tts_bg, tts_request_id, audio_path, filename, assistant_response,
                user_id, session_id, socketio
            )
            tts_pending = True

        return jsonify({
            "response": assistant_response,
            "audio_url": audio_url,
            "rms_data": rms_data,
            "tts_pending": tts_pending,
            "tts_request_id": tts_request_id,
        })
    except Exception as e:
        print(f"❌ 对话接口错误：{str(e)}")
        return jsonify({"error": "服务器错误，请稍后再试"}), 500
