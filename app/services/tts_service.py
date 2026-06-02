import os
import uuid
import wave
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import config

_tts = None
_voice_path = None
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="bg-worker")


def initialize() -> bool:
    global _tts, _voice_path
    try:
        from indextts.infer import IndexTTS
        _tts = IndexTTS(
            model_dir=config.INDEX_TTS_MODEL_DIR,
            cfg_path=config.INDEX_TTS_CFG_PATH,
        )
        _voice_path = config.INDEX_TTS_VOICE_PATH
        print("✅ TTS初始化成功")
        return True
    except Exception as e:
        print(f"❌ TTS初始化失败：{str(e)}")
        return False


def is_available() -> bool:
    return _tts is not None and _voice_path is not None


def get_executor() -> ThreadPoolExecutor:
    return _executor


def generate_audio_path() -> tuple:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    short_id = uuid.uuid4().hex[:8]
    filename = f"output_{timestamp}_{short_id}.wav"
    path = os.path.join(config.AUDIO_OUTPUT_DIR, filename)
    return path, filename


def infer(response_text: str, output_path: str) -> None:
    if not is_available():
        raise RuntimeError("TTS 未初始化")
    os.makedirs(config.AUDIO_OUTPUT_DIR, exist_ok=True)
    _tts.infer(_voice_path, response_text, output_path=output_path)


def calculate_rms(audio_path: str) -> list:
    try:
        with wave.open(audio_path, "rb") as wf:
            sample_rate = wf.getframerate()
            sample_width = wf.getsampwidth()
            n_channels = wf.getnchannels()
            n_frames = wf.getnframes()

            print(
                f"[RMS调试] 采样率:{sample_rate}, 宽度:{sample_width}, "
                f"声道:{n_channels}, 帧数:{n_frames}"
            )

            raw_data = wf.readframes(n_frames)
            if sample_width == 1:
                audio_data = np.frombuffer(raw_data, dtype=np.uint8).astype(np.float64)
                audio_data = (audio_data - 128) / 128.0
            elif sample_width == 2:
                audio_data = np.frombuffer(raw_data, dtype=np.int16).astype(np.float64)
                audio_data = audio_data / 32768.0
            else:
                raise ValueError(f"不支持的采样宽度：{sample_width}")

            if n_channels == 2:
                audio_data = audio_data.reshape(-1, 2).mean(axis=1)

            frame_duration = 0.02
            frame_size = int(sample_rate * frame_duration)
            if frame_size <= 0:
                raise ValueError(f"无效帧大小: {frame_size}")

            num_frames = len(audio_data) // frame_size
            if num_frames == 0:
                return []

            truncated = audio_data[: num_frames * frame_size]
            frames = truncated.reshape(num_frames, frame_size)
            rms_array = np.sqrt(np.mean(np.square(frames), axis=1))

            max_rms = float(np.max(rms_array)) if rms_array.size > 0 else 0.01
            if max_rms < 0.001:
                max_rms = 0.01

            normalized = np.clip(rms_array / max_rms, 0.0, 1.0).tolist()
            return normalized
    except Exception as e:
        print(f"❌ 计算音频RMS失败：{str(e)}")
        return []
