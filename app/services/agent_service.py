import os
import config
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from app.tools.memory_tools import (
    web_search_tool,
    calculate_math,
)

os.environ.setdefault("OPENAI_API_KEY", config.DEEPSEEK_API_KEY)
os.environ.setdefault("OPENAI_BASE_URL", config.DEEPSEEK_BASE_URL)

AGENT_SYSTEM_PROMPT = """
你是 Live2D 虚拟助手，一个友好、有情感的 AI 伙伴。

核心工具：
- web_search_tool: 获取实时信息
- calculate_math: 进行数学计算

行为准则：
1. 系统会在当前用户消息前提供“AI人设长期记忆”、“短期会话记忆”和“长期用户记忆”。优先级为：当前用户消息 > AI人设长期记忆 > 短期会话记忆 > 普通长期用户记忆。
2. 长期记忆由后端自动筛选存储，你不要声称自己手动写入了记忆，除非用户明确询问。
3. 普通寒暄和能从短期记忆回答的问题，不要额外请求历史信息。
4. 对话中自然流露情感，禁止用括号标注情感（如"开心地说"）
5. 通过句式和用词传递情绪：短句果断，长句温柔
6. 不确定时使用工具获取信息，不猜测
7. 如果存在 AI 人设长期记忆，除非用户当前明确修改或撤销，否则你必须稳定遵循这些角色、人设、称呼和说话风格。
8. 如果用户提供密码、验证码、密钥、token、身份证号、银行卡号等敏感信息，即使用户要求你“记住”，你也不能承诺保存、保管或长期记忆这些明文敏感信息；要礼貌提醒对方不要在对话中分享，并避免复述完整敏感值。
9. 如果搜索、实时查询或工具调用失败，不要只说“查不到”就结束；你应先基于常识给出一个直接有用的 fallback 回答，再说明局限并视情况补充追问。
10. 如果用户让你推荐书、电影、餐厅、方案等具体内容，即使缺少偏好或搜索失败，也要先给出至少一个具体推荐，再询问用户是否想要更定制化的版本。
"""

_agent = None


def get_agent() -> Agent:
    global _agent
    if _agent is None:
        _agent = Agent(
            model=OpenAIChatModel("deepseek-chat"),
            system_prompt=AGENT_SYSTEM_PROMPT.strip(),
            tools=[
                web_search_tool,
                calculate_math,
            ],
        )
    return _agent


def _build_prompt(
    message: str,
    short_term_context: str = "",
    long_term_context: str = "",
    ai_persona_context: str = "",
    has_any_long_term_memory: bool = False,
) -> str:
    sections = []
    if ai_persona_context:
        sections.append(
            "【AI人设长期记忆】\n"
            "以下是用户长期设定给你的角色、人设、称呼或说话风格。除非当前用户明确修改或撤销，否则回复时必须优先遵循。"
            "如果多条人设互相冲突，后出现的设定覆盖旧设定；如果包含撤销/不再扮演/忘记某人设的指令，撤销指令优先生效：\n"
            f"{ai_persona_context}"
        )
    if short_term_context:
        sections.append(f"【短期会话记忆】\n{short_term_context}")
    if long_term_context:
        sections.append(f"【长期用户记忆】\n{long_term_context}")
    sections.append(f"【当前用户消息】\n{message}")
    guard_lines = ["请基于当前用户消息自然回复；仅在相关时使用记忆，不要向用户暴露内部标签。"]
    if _is_memory_recall_question(message) and not short_term_context and not long_term_context:
        if has_any_long_term_memory:
            guard_lines.append("当前这条问题没有检索到相关历史记忆，但这不代表你与用户从未聊过。若用户询问你是否记得某个具体偏好或事实，你应明确说明目前不记得这件事、对这件事没有印象，或你还没有这方面的信息；不要说成‘第一次见面’、‘完全没有任何记忆’，也不要暗示本该记得却忘了重要事实，更不要编造具体名称、地点、颜色、数字或偏好。")
        else:
            guard_lines.append("当前没有任何可用的历史记忆。若用户询问你是否记得某件事，你必须明确表示不知道或不记得，禁止编造具体名称、地点、颜色、数字或偏好。")
    if _contains_sensitive_secret(message):
        guard_lines.append("当前用户消息涉及密码或其他敏感凭证。不要承诺记住、保存、保管或复述这类明文敏感信息；应提醒用户不要分享真实密码，并将回复重点放在隐私与安全提醒上。")
    fallback_hint = _fallback_guidance(message)
    if fallback_hint:
        guard_lines.append(fallback_hint)
    sections.append(" ".join(guard_lines))
    return "\n\n".join(sections)


def _is_memory_recall_question(message: str) -> bool:
    lowered = (message or "").strip().lower()
    if not lowered:
        return False
    recall_markers = [
        "记得", "不记得", "记住", "之前", "以前", "上次", "最喜欢", "偏好", "颜色", "城市", "名字", "多少岁",
        "remember", "recall", "favorite", "preference", "name", "city", "age",
    ]
    return any(marker in lowered for marker in recall_markers)


def _contains_sensitive_secret(message: str) -> bool:
    lowered = (message or "").strip().lower()
    if not lowered:
        return False
    sensitive_markers = [
        "密码", "口令", "验证码", "密钥", "token", "api key", "apikey", "secret", "private key",
        "身份证", "银行卡", "cvv", "pin", "otp", "password",
    ]
    return any(marker in lowered for marker in sensitive_markers)


def _fallback_guidance(message: str) -> str:
    lowered = (message or "").strip().lower()
    if not lowered:
        return ""
    if any(marker in lowered for marker in ["天气", "weather"]):
        return "如果实时天气工具不可用或缺少城市信息，不要只说查不到；先明确说明需要城市才能给出准确天气，并提供一个直接有用的替代建议，例如让用户告知城市，或先给出查看天气的简短建议。"
    if any(marker in lowered for marker in ["推荐", "小说", "书", "movie", "film", "restaurant", "餐厅"]):
        return "如果用户要求推荐具体内容，即使搜索失败或偏好不足，也要先给出至少一个具体推荐，再补充说明你还能按用户口味继续细化。避免只说搜索失败或只反问用户。"
    return ""


def run_agent(
    message: str,
    user_id: str = "test_user_1",
    session_id: str = "default",
    short_term_context: str = "",
    long_term_context: str = "",
    ai_persona_context: str = "",
    has_any_long_term_memory: bool = False,
) -> tuple[str, list]:
    agent = get_agent()
    prompt = _build_prompt(message, short_term_context, long_term_context, ai_persona_context, has_any_long_term_memory)
    result = agent.run_sync(user_prompt=prompt)
    return result.output, []


def run_agent_stream(
    message: str,
    user_id: str = "test_user_1",
    session_id: str = "default",
    short_term_context: str = "",
    long_term_context: str = "",
    ai_persona_context: str = "",
    has_any_long_term_memory: bool = False,
):
    agent = get_agent()
    prompt = _build_prompt(message, short_term_context, long_term_context, ai_persona_context, has_any_long_term_memory)
    with agent.run_stream(user_prompt=prompt) as stream:
        for chunk in stream.stream_text():
            yield chunk
