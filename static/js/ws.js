const WS = {
    _socket: null,
    _userId: "test_user_1",
    _sessionId: "default",
    _ready: false,
    _pendingEmits: [],

    init(apiBase) {
        this._sessionId = window.sessionStorage.getItem("chat_session_id");
        if (!this._sessionId) {
            this._sessionId = `session_${Date.now()}_${Math.random().toString(16).slice(2)}`;
            window.sessionStorage.setItem("chat_session_id", this._sessionId);
        }
        this._socket = io.connect(apiBase);

        this._socket.on("connect", () => {
            console.log("WebSocket连接成功");
            this._ready = false;
            this.emit("register_session", { user_id: this._userId, session_id: this._sessionId });
            document.getElementById("live2dStatus").className = "status-indicator status-online";
            document.getElementById("live2dStatusText").textContent = "虚拟角色已连接";
        });

        this._socket.on("disconnect", () => {
            console.log("WebSocket连接断开");
            this._ready = false;
            document.getElementById("live2dStatus").className = "status-indicator status-offline";
            document.getElementById("live2dStatusText").textContent = "虚拟角色已断开";
        });

        this._socket.on("session_registered", () => {
            this._ready = true;
            while (this._pendingEmits.length) {
                const pending = this._pendingEmits.shift();
                this._socket.emit(pending.event, pending.data);
            }
            if (typeof Chat !== "undefined") {
                Chat.setVoiceStatus("idle", "语音通道已就绪，回复后我会开口说话");
            }
        });

        this._socket.on("new_message", (data) => {
            Live2D.handleMessageForAnimation(data);
            if (data.audio_url && data.rms_data) {
                Chat._currentRmsData = data.rms_data;
            }
        });

        this._socket.on("animation_trigger", (data) => {
            if (data.type === "random") Live2D.triggerRandomAnimation();
        });

        this._socket.on("audio_ready", (data) => {
            if (data.audio_url && typeof Chat !== "undefined") {
                Chat.clearTtsWait();
                Chat.setVoiceStatus("ready", "语音合成完成，马上播放...");
                Chat._playAudio(data);
            }
        });

        this._socket.on("audio_failed", (data) => {
            if (typeof Chat !== "undefined") {
                Chat.handleAudioFailed(data && data.message);
            }
        });

        this._socket.on("memory_updated", () => {
            if (typeof Chat !== "undefined") Chat.loadMemories();
        });
    },

    getUserId() {
        return this._userId;
    },

    getSessionId() {
        return this._sessionId;
    },

    isReady() {
        return this._ready;
    },

    emit(event, data) {
        if (!this._socket) return;
        if (event === "register_session" || this._ready) {
            this._socket.emit(event, data);
            return;
        }
        this._pendingEmits.push({ event, data });
    },
};
