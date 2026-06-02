from flask_socketio import emit, join_room


def _room_name(user_id: str, session_id: str) -> str:
    return f"user:{user_id}:session:{session_id}"


def register_events(socketio):

    @socketio.on("connect")
    def handle_connect():
        print("✅ WebSocket客户端已连接")
        emit("response", {"data": "连接成功"})

    @socketio.on("disconnect")
    def handle_disconnect():
        print("ℹ️ WebSocket客户端已断开连接")

    @socketio.on("chat_message")
    def handle_chat_message(data):
        print(f"ℹ️ 收到聊天消息: {data.get('message', '')}")
        user_id = data.get("user_id", "test_user_1")
        session_id = data.get("session_id", "default")
        emit("new_message", data, room=_room_name(user_id, session_id))

    @socketio.on("register_session")
    def handle_register_session(data):
        user_id = data.get("user_id", "test_user_1")
        session_id = data.get("session_id", "default")
        room = _room_name(user_id, session_id)
        join_room(room)
        print(f"✅ WebSocket会话已加入房间：{room}")
        emit("session_registered", {"user_id": user_id, "session_id": session_id})

    @socketio.on("trigger_animation")
    def handle_trigger_animation(data):
        print(f"ℹ️ 触发动画指令: {data}")
        user_id = data.get("user_id", "test_user_1")
        session_id = data.get("session_id", "default")
        emit("animation_trigger", data, room=_room_name(user_id, session_id))
