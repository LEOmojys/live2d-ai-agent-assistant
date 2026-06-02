import os

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

LIVE2D_MODEL_ROOT = os.path.join(os.path.dirname(__file__), "static", "models")
AUDIO_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "static", "audio")
DB_PATH = os.path.join(os.path.dirname(__file__), "chroma_db")

MEM0_CONFIG = {
    "llm": {
        "provider": "deepseek",
        "config": {
            "model": "deepseek-v4-pro",
            "temperature": 0.5,
            "max_tokens": 2000,
            "api_key": DEEPSEEK_API_KEY,
        },
    },
    "embedder": {
        "provider": "huggingface",
        "config": {
            "model": "/home/chen/.cache/modelscope/hub/models/BAAI/bge-m3",
        },
    },
    "vector_store": {
        "provider": "chroma",
        "config": {
            "collection_name": "test_memory",
            "path": DB_PATH,
        },
    },
    "memory": {
        "retention_strategy": "recent",
        "max_entries": 300,
        "similarity_threshold": 0.85,
    },
}

MEMORY_OPTIMIZATION = {
    "dedup_enabled": True,
    "dedup_threshold": 0.7,
    "summarize_threshold": 200,
    "max_summaries": 10,
}

SHORT_TERM_MEMORY = {
    "max_turns": 12,
    "max_message_chars": 1200,
    "session_ttl_seconds": 24 * 60 * 60,
}

LONG_TERM_MEMORY = {
    "retrieval_limit": 5,
    "persona_retrieval_limit": 4,
    "promotion_min_chars": 6,
    "durable_marker_min_chars": 8,
}

REQUEST_LIMITS = {
    "max_message_chars": 4000,
    "max_user_id_chars": 80,
    "max_session_id_chars": 80,
}

INDEX_TTS_MODEL_DIR = "/home/chen/wzy/Langchain/index-tts/checkpoints"
INDEX_TTS_CFG_PATH = "/home/chen/wzy/Langchain/index-tts/checkpoints/config.yaml"
INDEX_TTS_VOICE_PATH = "/home/chen/wzy/Langchain/index-tts/tests/sample_prompt.wav"

FLASK_SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", os.urandom(32).hex())
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))
FLASK_HOST = os.environ.get("FLASK_HOST", "0.0.0.0")
