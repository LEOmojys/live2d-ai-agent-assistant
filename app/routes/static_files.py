import os
from flask import Blueprint, send_file
import config

static_bp = Blueprint("static_files", __name__)


@static_bp.route("/static/audio/<filename>")
def serve_audio(filename):
    audio_path = os.path.join(config.AUDIO_OUTPUT_DIR, filename)
    if not os.path.exists(audio_path):
        return "Audio file not found", 404
    return send_file(audio_path, mimetype="audio/wav")


@static_bp.route("/live2d/<path:filename>")
def serve_live2d(filename, models_root=None):
    root = models_root or config.LIVE2D_MODEL_ROOT
    model_path = os.path.join(root, filename)
    if not os.path.abspath(model_path).startswith(os.path.abspath(root)):
        return "Access denied", 403
    if not os.path.exists(model_path):
        return "Live2D file not found", 404

    if filename.endswith(".json"):
        mimetype = "application/json"
    elif filename.endswith((".png", ".jpg", ".jpeg")):
        mimetype = "image/png" if filename.endswith(".png") else "image/jpeg"
    elif filename.endswith(".bin"):
        mimetype = "application/octet-stream"
    else:
        mimetype = "application/octet-stream"
    return send_file(model_path, mimetype=mimetype)
