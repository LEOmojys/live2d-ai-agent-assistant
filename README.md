# Live2D AI Agent Assistant

Live2D AI Agent Assistant 是一个基于 Flask、pydantic-ai、mem0 与 Chroma 构建的 Web 智能助手项目。项目提供网页端对话界面，支持大模型对话、上下文记忆、长期用户记忆、角色设定保持、工具调用和 Live2D 虚拟形象展示。

## Features

- **AI Agent**: 基于 `pydantic-ai` 构建智能体运行时，支持兼容 OpenAI API 的大模型服务。
- **Conversation Memory**: 支持短期会话记忆和长期用户记忆，用于保持上下文连续性。
- **Persona Persistence**: 支持保存并遵循用户设置的助手角色、人设和说话风格。
- **Tool Calling**: 内置数学计算工具，并预留外部信息检索工具接口。
- **Live2D Interface**: 在 Web 页面中展示 Live2D 虚拟形象，提供更具表现力的交互体验。
- **Optional TTS**: 可选接入 IndexTTS，用于生成助手语音。
- **Evaluation Suite**: 提供评估脚本和样例数据集，用于测试对话、记忆、工具调用和人设保持能力。

## Project Structure

```text
.
├── app/
│   ├── routes/              # HTTP routes
│   ├── services/            # Agent, LLM, memory and TTS services
│   ├── tools/               # Agent tools
│   └── websocket/           # WebSocket events
├── evaluation/
│   ├── datasets/            # Evaluation datasets
│   ├── runner.py            # Evaluation runner
│   ├── scorer.py            # Scoring logic
│   └── reporter.py          # Report generation
├── static/
│   ├── css/
│   ├── js/
│   ├── models/              # Live2D model assets
│   └── audio/               # Generated audio files
├── templates/               # HTML templates
├── main.py                  # Application entry point
├── config.py                # Application configuration
├── requirements.txt         # Core dependencies
├── requirements-optional-tts.txt
└── bootstrap_env.sh         # Environment setup script
```

## Requirements

- Python 3.10+
- DeepSeek API or another OpenAI-compatible chat model service
- Local embedding model for the memory system
- Optional: IndexTTS runtime and model files for speech synthesis

## Installation

Create and activate a dedicated Python environment:

```bash
bash bootstrap_env.sh
source .venv/bin/activate
```

Alternatively, install dependencies manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

## Configuration

Set the required environment variables before running the application:

```bash
export DEEPSEEK_API_KEY="your_api_key"
export DEEPSEEK_BASE_URL="https://api.deepseek.com"
export FLASK_SECRET_KEY="your_flask_secret_key"
export FLASK_HOST="0.0.0.0"
export FLASK_PORT="5000"
```

Update local paths in `config.py` as needed, including:

- embedding model path
- Chroma database path
- Live2D model directory
- optional IndexTTS model paths

## Running the Application

```bash
source .venv/bin/activate
python main.py
```

Open the web interface:

```text
http://localhost:5000
```

## Evaluation

Run the sample evaluation suite:

```bash
python -m evaluation.runner \
  --dataset evaluation/datasets/sample_scenarios.json \
  --mode full \
  --use-llm-judge
```

Evaluation reports are generated under `evaluation/output/`.

## Optional TTS

The core environment does not install IndexTTS by default. To enable TTS, install the optional dependencies in a compatible environment:

```bash
pip install -r requirements-optional-tts.txt
```

The application can run without TTS; speech synthesis is enabled only when the TTS runtime is available.

## Notes

- Do not commit real API keys, access tokens, passwords, or private credentials.
- Generated runtime data such as Chroma databases, audio files, cache files, and evaluation outputs should generally be excluded from version control.
- If Live2D SDK files or third-party model assets are included, ensure their licenses allow redistribution.
