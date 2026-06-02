#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${1:-python3}"
VENV_DIR=".venv"

if [ ! -d "$VENV_DIR" ]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --upgrade pip setuptools wheel
"$VENV_DIR/bin/python" -m pip install -r requirements.txt

cat <<'EOF'

Core environment is ready.

Activate it with:
  source .venv/bin/activate

Then run:
  python main.py
  python -m evaluation.runner --dataset evaluation/datasets/sample_scenarios.json --mode full --use-llm-judge

Note:
  TTS (indextts) is intentionally excluded from this environment because its
  pinned transformers/tokenizers versions conflict with the memory stack.
  See requirements-optional-tts.txt if you need a separate TTS environment.

EOF
