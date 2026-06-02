import os
import config
from app import create_app, init_services, socketio

app = create_app()

init_services()


if __name__ == "__main__":
    if not os.path.exists(config.LIVE2D_MODEL_ROOT):
        print(f"⚠️  Live2D模型目录不存在：{config.LIVE2D_MODEL_ROOT}")
        print("   请修改 config.py 中的 LIVE2D_MODEL_ROOT 为正确的模型路径")

    print(f"✅ 服务启动中，访问 http://localhost:{config.FLASK_PORT}")
    socketio.run(app, debug=False, host=config.FLASK_HOST, port=config.FLASK_PORT)
