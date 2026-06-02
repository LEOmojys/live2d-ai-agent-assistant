import os
from app.services import memory_service
from app.services import llm_client
from app.services import tts_service
import config


def search_user_memories(query: str, user_id: str = "test_user_1") -> str:
    """Search the user's long-term memory for relevant past conversations and facts.
    Use this before answering questions that may relate to past interactions."""
    results = memory_service.search_memories(query, user_id)
    items = results.get("results", [])
    if not items:
        return "未找到相关记忆"
    return "\n".join([f"- {m['memory']}" for m in items])


def store_to_memory(content: str, user_id: str = "test_user_1") -> str:
    """Store an important fact or conversation snippet to the user's long-term memory.
    Use this when the user shares something worth remembering."""
    memory_service.add_memory(
        [{"role": "user", "content": content}],
        user_id=user_id,
    )
    return f"已存储记忆：{content[:100]}"


def web_search_tool(query: str) -> str:
    """Search the web for current information.
    Use this when you need real-time data, news, or facts beyond your knowledge cutoff."""
    return f"[联网搜索功能待接入] 查询：{query}"


def calculate_math(expression: str) -> str:
    """Evaluate a mathematical expression safely.
    Supports +, -, *, /, **, %, and parentheses."""
    allowed = set("0123456789.+-*/()% ")
    if not all(c in allowed for c in expression):
        return "表达式包含不支持的字符"
    try:
        result = eval(expression, {"__builtins__": {}}, {})
        return f"{expression} = {result}"
    except Exception as e:
        return f"计算错误：{str(e)}"


def generate_speech(text: str, user_id: str = "test_user_1") -> str:
    """Generate text-to-speech audio for the given text.
    Returns the URL path to the audio file."""
    if not tts_service.is_available():
        return "TTS 服务未就绪"
    audio_path, filename = tts_service.generate_audio_path()
    tts_service.infer(text, audio_path)
    rms_data = tts_service.calculate_rms(audio_path)
    audio_url = f"/static/audio/{filename}"
    return f"语音已生成：{audio_url}（{len(rms_data)}帧）"
