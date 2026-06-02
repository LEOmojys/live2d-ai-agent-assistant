import os
from flask import Flask, render_template
from flask_cors import CORS
from flask_socketio import SocketIO
import config
from app.routes.chat import chat_bp
from app.routes.memory import memory_bp
from app.routes.static_files import static_bp
from app.websocket.events import register_events
from app.services import memory_service, tts_service, llm_client

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

socketio = SocketIO(cors_allowed_origins="*")


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder=os.path.join(_PROJECT_ROOT, "templates"),
        static_folder=os.path.join(_PROJECT_ROOT, "static"),
    )
    app.config["SECRET_KEY"] = config.FLASK_SECRET_KEY
    CORS(app)

    socketio.init_app(app, cors_allowed_origins="*")
    app.extensions["socketio"] = socketio

    register_events(socketio)
    register_blueprints(app)
    register_routes(app)

    return app


def register_routes(app: Flask):
    @app.route("/")
    def index():
        model_path = "/static/models/白薄荷挑染_vts/白薄荷挑染.model3.json"
        return render_template("index.html", model_path=model_path)


def register_blueprints(app: Flask):
    app.register_blueprint(chat_bp)
    app.register_blueprint(memory_bp)
    app.register_blueprint(static_bp)


def init_services():
    memory_service.bootstrap()
    tts_service.initialize()
