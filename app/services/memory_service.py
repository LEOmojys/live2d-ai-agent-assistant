import os
import shutil
import threading
from difflib import SequenceMatcher
from mem0 import Memory
import config


_memory = None
_memory_lock = threading.Lock()
_memory_ready = threading.Event()


def _initialize_memory() -> bool:
    global _memory
    with _memory_lock:
        for attempt in range(3):
            try:
                if attempt > 0:
                    _clean_database()
                _memory = Memory.from_config(config.MEM0_CONFIG)
                print("✅ 记忆对象初始化成功")
                return True
            except Exception as e:
                print(f"❌ 第{attempt+1}次初始化失败：{str(e)}")
                if attempt == 2:
                    print("❌ 记忆系统初始化失败，部分功能可能异常")
                    return False
    return False


def _clean_database() -> bool:
    if os.path.exists(config.DB_PATH):
        try:
            shutil.rmtree(config.DB_PATH)
            print(f"✅ 已清理旧数据库：{config.DB_PATH}")
            return True
        except Exception as e:
            print(f"❌ 清理数据库失败：{str(e)}")
            return False
    print("ℹ️  数据库不存在，无需清理")
    return True


def bootstrap():
    from concurrent.futures import ThreadPoolExecutor
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mem-init")
    executor.submit(_init_and_signal)
    executor.shutdown(wait=False)


def initialize_memory() -> bool:
    ok = _initialize_memory()
    if ok:
        _memory_ready.set()
    return ok


def _init_and_signal():
    if _initialize_memory():
        _memory_ready.set()


def is_ready() -> bool:
    return _memory_ready.is_set()


def get_memory() -> Memory:
    return _memory


def search_memories(query: str, user_id: str = "test_user_1") -> dict:
    mem = get_memory()
    if not mem:
        return {"results": []}
    try:
        result = mem.search(query=query, user_id=user_id)
        print(f"[调试] 检索到 {len(result.get('results', []))} 条相关记忆")
        return result
    except Exception as e:
        print(f"⚠️  记忆检索出错：{str(e)}")
        return {"results": []}


def add_memory(messages: list, user_id: str = "test_user_1", infer: bool = True) -> bool:
    mem = get_memory()
    if not mem:
        return False
    try:
        result = mem.add(messages, user_id=user_id, infer=infer)
        if not (result and "results" in result and result["results"]):
            if infer:
                print("⚠️  智能存储失败，尝试直接存储")
                fallback = mem.add(messages, user_id=user_id, infer=False)
                if not fallback:
                    return False
            else:
                return False
        print("✅ 对话已存入记忆")
        return True
    except Exception as e:
        print(f"⚠️  存储记忆出错：{str(e)}")
        return False


def add_raw_memory_text(memory_text: str, user_id: str = "test_user_1") -> bool:
    mem = get_memory()
    if not mem or not (memory_text or "").strip():
        return False
    try:
        result = mem.add([{"role": "user", "content": memory_text.strip()}], user_id=user_id, infer=False)
        if not result:
            return False
        print("✅ 原文记忆已存入")
        return True
    except Exception as e:
        print(f"⚠️  原文存储记忆出错：{str(e)}")
        return False


def format_search_results(results: dict, limit: int | None = None) -> str:
    items = results.get("results", []) if results else []
    if not items:
        return ""
    max_items = limit or config.LONG_TERM_MEMORY.get("retrieval_limit", 5)
    lines = []
    for item in items[:max_items]:
        memory_text = item.get("memory", "").strip()
        if memory_text:
            lines.append(f"- {memory_text}")
    return "\n".join(lines)


def _deduplicate_memory_items(results: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for item in results:
        memory_id = item.get("id")
        memory_text = item.get("memory", "").strip()
        key = memory_id or memory_text
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def is_ai_persona_instruction(text: str) -> bool:
    content = (text or "").strip()
    if not content:
        return False
    lowered = content.lower()

    ai_subjects = [
        "你是", "你叫", "你的名字", "你的身份", "你的人设", "你的角色", "你的设定",
        "你现在是", "你以后是", "以后你是", "从现在开始你是", "你要扮演", "请扮演",
        "扮演", "角色扮演", "人设", "设定为", "叫做", "称呼自己",
        "you are", "your name", "your persona", "your role", "act as", "roleplay as",
        "pretend to be", "from now on you are",
    ]
    persona_traits = [
        "猫娘", "女仆", "助手", "伙伴", "侦探", "老师", "姐姐", "妹妹", "ai", "assistant",
        "语气", "口吻", "性格", "身份", "角色", "人设", "persona", "character", "tone",
    ]
    reset_markers = [
        "不再扮演", "别再扮演", "不要再扮演", "取消人设", "忘记你是", "不再是",
        "stop acting as", "do not act as", "no longer be",
    ]

    if any(marker in lowered for marker in reset_markers):
        return True
    if any(keyword in lowered for keyword in ai_subjects):
        return True
    return any(trait in lowered for trait in persona_traits) and any(subject in lowered for subject in ["你", "ai", "assistant"])


def _build_ai_persona_storage_text(user_msg: str) -> str:
    return f"用户给AI助手设定的人设/角色/说话风格，需要在之后对话中保持或按后续修改更新：{user_msg.strip()}"


def _is_correction_message(text: str) -> bool:
    lowered = (text or "").strip().lower()
    correction_markers = [
        "说错了", "不是", "更正", "改过来", "更新", "纠正", "弄错了", "前面说错了",
        "correct", "wrong", "mistake", "actually", "update",
    ]
    return any(marker in lowered for marker in correction_markers)


def _extract_profile_fields(text: str) -> dict[str, str]:
    import re

    content = (text or "").strip()
    fields: dict[str, str] = {}

    name_match = re.search(r"我叫([\u4e00-\u9fffA-Za-z0-9_·]{1,20})", content)
    if name_match:
        fields["name"] = name_match.group(1)

    age_match = re.search(r"(?:今年|现在)?\D{0,4}(\d{1,3})岁", content)
    if age_match:
        fields["age"] = age_match.group(1)

    city_match = re.search(r"(?:住在|来自)([\u4e00-\u9fffA-Za-z0-9_·]{1,20})", content)
    if city_match:
        fields["city"] = city_match.group(1)

    return fields


def _merge_profile_fields(existing_results: dict | None, update_text: str) -> dict[str, str]:
    merged: dict[str, str] = {}
    for item in existing_results.get("results", []) if existing_results else []:
        merged.update({k: v for k, v in _extract_profile_fields(item.get("memory", "")).items() if v and k not in merged})
    merged.update(_extract_profile_fields(update_text))
    return merged


def _get_all_memory_results(user_id: str) -> dict:
    mem = get_memory()
    if not mem:
        return {"results": []}
    try:
        return mem.get_all(user_id=user_id) or {"results": []}
    except Exception as e:
        print(f"⚠️  获取全量记忆用于合并失败：{str(e)}")
        return {"results": []}


def _build_canonical_profile_memory(fields: dict[str, str]) -> str:
    parts: list[str] = []
    if fields.get("name"):
        parts.append(f"我叫{fields['name']}")
    if fields.get("city"):
        parts.append(f"住在{fields['city']}")
    if fields.get("age"):
        parts.append(f"今年{fields['age']}岁")
    return "，".join(parts) + "。" if parts else ""


def _is_ai_persona_memory(memory_text: str) -> bool:
    text = (memory_text or "").strip().lower()
    if not text:
        return False
    markers = [
        "[ai人设]", "ai role", "ai trait", "ai persona", "ai assistant", "assistant role",
        "assistant persona", "role-playing", "character setting", "用户给ai助手设定",
        "ai助手", "助手设定", "助手人设", "助手角色", "人设", "角色扮演", "说话风格",
    ]
    return any(marker in text for marker in markers)


def retrieve_ai_persona_context(user_id: str = "test_user_1") -> str:
    mem = get_memory()
    if mem:
        try:
            all_memories = mem.get_all(user_id=user_id)
            items = all_memories.get("results", []) if all_memories else []
            persona_items = [item for item in items if _is_ai_persona_memory(item.get("memory", ""))]
            if persona_items:
                limit = int(config.LONG_TERM_MEMORY.get("persona_retrieval_limit", 4))
                return format_search_results({"results": persona_items[-limit:]}, limit=limit)
        except Exception as e:
            print(f"⚠️  AI人设记忆全量检索失败，降级为向量检索：{str(e)}")

    queries = [
        "AI人设 AI助手角色 角色扮演 说话风格 用户给AI助手的设定",
        "AI role AI persona assistant character setting role-playing speaking style",
    ]
    collected = []
    for query in queries:
        results = search_memories(query, user_id)
        collected.extend(results.get("results", []) if results else [])

    persona_items = [item for item in _deduplicate_memory_items(collected) if _is_ai_persona_memory(item.get("memory", ""))]
    limit = int(config.LONG_TERM_MEMORY.get("persona_retrieval_limit", 4))
    return format_search_results({"results": persona_items}, limit=limit)


def _extract_memory_aspects(text: str) -> set[str]:
    lowered = (text or "").lower()
    aspect_keywords = {
        "name": ["名字", "我叫", "叫", "name"],
        "age": ["几岁", "多少岁", "今年", "岁", "age"],
        "city": ["住在", "城市", "来自", "哪里", "哪儿", "city"],
        "color": ["颜色", "红色", "蓝色", "绿色", "紫色", "color"],
        "food": ["吃", "苹果", "蛋糕", "水果", "食物", "food"],
        "persona": ["人设", "角色", "扮演", "猫娘", "语气", "风格", "persona"],
    }
    aspects: set[str] = set()
    for aspect, keywords in aspect_keywords.items():
        if any(keyword in lowered for keyword in keywords):
            aspects.add(aspect)
    return aspects


def _is_memory_relevant(query: str, memory_text: str) -> bool:
    query_aspects = _extract_memory_aspects(query)
    if not query_aspects:
        return True
    memory_aspects = _extract_memory_aspects(memory_text)
    if not memory_aspects:
        return True
    return bool(query_aspects & memory_aspects)


def _filter_relevant_results(query: str, results: dict) -> dict:
    items = results.get("results", []) if results else []
    filtered = [item for item in items if _is_memory_relevant(query, item.get("memory", ""))]
    return {"results": filtered}


def retrieve_long_term_context(query: str, user_id: str = "test_user_1") -> str:
    if not query.strip():
        return ""
    if not should_query_long_term(query):
        return ""
    results = search_memories(query, user_id)
    filtered_results = _filter_relevant_results(query, results)
    return format_search_results(filtered_results)


def should_query_long_term(query: str) -> bool:
    text = (query or "").strip()
    if not text:
        return False
    lowered = text.lower()
    low_value = {
        "你好", "您好", "hi", "hello", "早上好", "晚上好", "谢谢", "thanks", "thank you",
        "ok", "好的", "嗯", "啊",
    }
    if lowered in low_value:
        return False
    if len(text) >= 18:
        return True
    memory_keywords = [
        "记得", "记住", "之前", "以前", "上次", "我的", "我叫", "偏好", "喜欢", "讨厌",
        "你是", "你叫", "人设", "角色", "扮演", "说话风格", "语气", "设定",
        "remember", "before", "previous", "last time", "my", "prefer", "like", "dislike",
        "you are", "your role", "your persona", "act as", "roleplay",
    ]
    return any(keyword in lowered for keyword in memory_keywords)


def should_promote_to_long_term(user_msg: str, assistant_msg: str = "") -> bool:
    text = (user_msg or "").strip()
    if not text:
        return False

    lowered = text.lower()
    low_value = {
        "你好", "您好", "hi", "hello", "ok", "好的", "嗯", "啊", "谢谢", "thanks", "thank you",
    }
    if lowered in low_value:
        return False

    if is_ai_persona_instruction(text):
        return True

    explicit_keywords = [
        "记住", "帮我记", "你要记得", "remember", "keep in mind",
    ]
    personal_keywords = [
        "我叫", "我的名字", "我是", "我在", "我来自", "我喜欢", "我不喜欢", "我讨厌",
        "我希望", "我习惯", "我的偏好", "以后", "下次", "项目", "目标", "计划",
        "my name is", "i am", "i'm", "i work", "i live", "i like", "i dislike",
        "i prefer", "my preference", "next time", "my project", "my goal",
    ]
    if any(keyword in lowered for keyword in explicit_keywords + personal_keywords):
        return True

    if len(text) < int(config.LONG_TERM_MEMORY.get("promotion_min_chars", 6)):
        return False

    durable_markers = ["长期", "一直", "经常", "每次", "总是", "不要", "需要", "偏好"]
    durable_min = int(config.LONG_TERM_MEMORY.get("durable_marker_min_chars", 8))
    return any(marker in text for marker in durable_markers) and len(text) >= durable_min


def promote_exchange_to_long_term(
    user_msg: str,
    assistant_msg: str,
    user_id: str = "test_user_1",
) -> bool:
    if not should_promote_to_long_term(user_msg, assistant_msg):
        return False

    is_persona = is_ai_persona_instruction(user_msg)
    is_correction = _is_correction_message(user_msg)
    search_query = user_msg
    existing = search_memories(search_query, user_id)
    memory_text = _build_ai_persona_storage_text(user_msg) if is_persona else user_msg
    canonical_memory = ""
    if is_correction and not is_persona:
        merged_source = _get_all_memory_results(user_id)
        merged_fields = _merge_profile_fields(merged_source, user_msg)
        canonical_memory = _build_canonical_profile_memory(merged_fields)
        if canonical_memory:
            memory_text = canonical_memory
        existing = merged_source
    if is_correction:
        mem = get_memory()
        for item in existing.get("results", []) if existing else []:
            memory_id = item.get("id")
            if mem and memory_id:
                _delete_memory_by_id(mem, memory_id)
    if not is_persona and not is_correction and config.MEMORY_OPTIMIZATION.get("dedup_enabled", True):
        if is_similar_to_existing(memory_text, existing):
            print("ℹ️  检测到相似长期记忆，跳过重复存储")
            return False
    if is_persona:
        return add_raw_memory_text(memory_text, user_id=user_id)
    if is_correction and not is_persona and canonical_memory:
        return add_raw_memory_text(memory_text, user_id=user_id)
    infer = False if not is_persona else True
    return add_memory([{"role": "user", "content": memory_text}], user_id=user_id, infer=infer)


def _delete_memory_by_id(mem: Memory, memory_id: str) -> bool:
    try:
        if hasattr(mem, "delete"):
            mem.delete(memory_id=memory_id)
        else:
            mem._delete_memory(memory_id=memory_id)
        return True
    except Exception as e:
        print(f"❌ 删除单条记忆失败：{str(e)}")
        return False


def get_all_memories(user_id: str = "test_user_1") -> list:
    mem = get_memory()
    if not mem:
        return []
    try:
        result = mem.get_all(user_id=user_id)
        memories = []
        if result and "results" in result:
            for m in result["results"]:
                memories.append({
                    "id": m.get("id", ""),
                    "content": m.get("memory", ""),
                    "timestamp": m.get("timestamp", ""),
                })
        return memories
    except Exception as e:
        print(f"❌ 获取记忆失败：{str(e)}")
        return []


def forget_all(user_id: str = "test_user_1") -> bool:
    mem = get_memory()
    if not mem:
        return True
    try:
        all_mems = mem.get_all(user_id=user_id)
        if all_mems and "results" in all_mems and all_mems["results"]:
            for m in all_mems["results"]:
                memory_id = m.get("id")
                if memory_id:
                    if not _delete_memory_by_id(mem, memory_id):
                        return False
            print(f"✅ 已删除用户 {user_id} 的所有记忆")
        return True
    except Exception as e:
        print(f"❌ 删除所有记忆失败：{str(e)}")
        return False


def forget_specific(user_id: str = "test_user_1", memory_content: str = "") -> int:
    mem = get_memory()
    if not mem or not memory_content:
        return 0
    try:
        relevant = mem.search(query=memory_content, user_id=user_id)
        deleted = 0
        if relevant and "results" in relevant and relevant["results"]:
            for m in relevant["results"]:
                memory_id = m.get("id")
                if memory_id:
                    if _delete_memory_by_id(mem, memory_id):
                        deleted += 1
        print(f"✅ 共删除 {deleted} 条相关记忆")
        return deleted
    except Exception as e:
        print(f"❌ 删除特定记忆失败：{str(e)}")
        return 0


def is_similar_to_existing(content: str, existing: dict, threshold: float = None) -> bool:
    if threshold is None:
        threshold = config.MEMORY_OPTIMIZATION.get("dedup_threshold", 0.7)
    if not existing or "results" not in existing or not existing["results"]:
        return False
    for mem in existing["results"]:
        mem_text = mem.get("memory", "")
        if not mem_text:
            continue
        ratio = SequenceMatcher(None, content.lower(), mem_text.lower()).ratio()
        if ratio >= threshold:
            return True
    return False


def maybe_summarize(user_id: str, llm_chat_fn) -> None:
    optimize = config.MEMORY_OPTIMIZATION
    threshold = optimize.get("summarize_threshold", 200)
    max_summaries = optimize.get("max_summaries", 10)
    try:
        mem = get_memory()
        all_mems = mem.get_all(user_id=user_id) if mem else None
        if not mem or not all_mems or "results" not in all_mems:
            return
        results = all_mems["results"]
        if len(results) < threshold:
            return

        existing_summaries = [m for m in results if "[摘要]" in m.get("memory", "")]
        if len(existing_summaries) >= max_summaries:
            return

        oldest = sorted(
            [m for m in results if "[摘要]" not in m.get("memory", "")],
            key=lambda m: m.get("timestamp", ""),
        )[:100]

        if len(oldest) < 50:
            return

        oldest_text = "\n".join([m.get("memory", "") for m in oldest])
        summary_prompt = f"请将以下用户对话历史压缩为一段简洁的摘要（不超过200字）：\n{oldest_text}"
        summary_response = llm_chat_fn(
            "你是记忆压缩助手，输出简洁摘要。",
            summary_prompt,
            max_tokens=400,
            temperature=0.2,
        )
        if not summary_response:
            return
        summary = f"[摘要] {summary_response}"

        if not add_memory([{"role": "assistant", "content": summary}], user_id=user_id):
            return
        for item in oldest:
            memory_id = item.get("id")
            if memory_id:
                _delete_memory_by_id(mem, memory_id)
        print(f"✅ 已生成记忆摘要：{summary[:80]}...")
    except Exception as e:
        print(f"⚠️  记忆摘要生成失败：{str(e)}")
