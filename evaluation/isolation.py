from __future__ import annotations

import copy
import tempfile
from pathlib import Path

import config
from app.services import llm_client
from app.services import memory_service
from app.services import session_memory_service


_ORIGINAL_DB_PATH = config.DB_PATH
_ORIGINAL_MEM0_CONFIG = copy.deepcopy(config.MEM0_CONFIG)


def prepare_isolated_memory(run_dir: Path, scenario_id: str) -> Path:
    db_root = Path(tempfile.mkdtemp(prefix=f"eval_{scenario_id}_", dir=run_dir))
    config.DB_PATH = str(db_root)
    config.MEM0_CONFIG["vector_store"]["config"]["path"] = str(db_root)
    config.MEM0_CONFIG["vector_store"]["config"]["collection_name"] = f"eval_{scenario_id}"
    memory_service._memory = None
    memory_service._memory_ready.clear()
    return db_root


def restore_memory_config() -> None:
    config.DB_PATH = _ORIGINAL_DB_PATH
    config.MEM0_CONFIG.clear()
    config.MEM0_CONFIG.update(copy.deepcopy(_ORIGINAL_MEM0_CONFIG))
    memory_service._memory = None
    memory_service._memory_ready.clear()
    llm_client._client = None


def ensure_memory_ready() -> bool:
    return memory_service.initialize_memory()


def clear_short_term_state(user_id: str, session_id: str) -> None:
    session_memory_service.clear_session(user_id, session_id)


def clear_user_memories(user_id: str) -> None:
    memory_service.forget_all(user_id)
