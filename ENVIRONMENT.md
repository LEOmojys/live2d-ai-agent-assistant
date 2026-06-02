# Environment setup

This repository should use a dedicated virtual environment instead of the shared `openllm` environment.

## Why

The shared environment has broad dependency conflicts, including:

- `transformers 4.45.0` vs `tokenizers 0.23.1`
- `mem0ai` vs `protobuf 6.x`
- `vllm`, `llamafactory`, and `indextts` requiring incompatible version ranges

Those conflicts break the memory initialization path used by the app and the evaluation runner.

## Recommended setup

Create and install the dedicated core environment:

```bash
bash bootstrap_env.sh
source .venv/bin/activate
```

## What the core environment includes

The core environment in `requirements.txt` is designed to run:

- Flask app
- pydantic-ai agent
- mem0 + chroma memory pipeline
- evaluation runner

Pinned compatibility-sensitive packages:

- `mem0ai==0.1.116`
- `protobuf==5.29.5`
- `sentence-transformers==5.1.0`
- `transformers==4.45.0`
- `tokenizers==0.20.3`

## TTS note

`indextts` depends on an older `transformers/tokenizers` stack and is therefore **not installed** in the core environment.

If you need TTS, create a separate environment and install:

```bash
pip install -r requirements-optional-tts.txt
```

The main app can still run without TTS; `tts_service.initialize()` already degrades gracefully when IndexTTS is unavailable.
