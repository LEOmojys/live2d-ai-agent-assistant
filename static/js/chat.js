const Chat = {
    _apiBase: null,
    _container: null,
    _input: null,
    _audioControl: null,
    _audioPlayer: null,
    _memoryList: null,
    _voiceStatus: null,
    _voiceStatusText: null,
    _lastAiMessage: null,
    _currentRmsData: [],
    _audioReadySinceLastSend: false,
    _frameDuration: 0.02,
    _syncTimer: null,
    _ttsWaitTimer: null,
    _ttsPollTimer: null,

    init(apiBase) {
        this._apiBase = apiBase;
        this._container = document.getElementById("chatContainer");
        this._input = document.getElementById("userInput");
        this._audioControl = document.getElementById("audioControl");
        this._audioPlayer = document.getElementById("audioPlayer");
        this._memoryList = document.getElementById("memoryList");
        this._voiceStatus = document.getElementById("voiceStatus");
        this._voiceStatusText = document.getElementById("voiceStatusText");

        document.getElementById("sendBtn").addEventListener("click", () => this.send());
        this._input.addEventListener("keypress", (e) => {
            if (e.key === "Enter") this.send();
        });
    },

    addMessage(content, sender) {
        const div = document.createElement("div");
        div.className = `message ${sender}-message`;
        const inner = document.createElement("div");
        inner.className = "message-content";
        inner.textContent = content;
        div.appendChild(inner);
        this._container.appendChild(div);
        this._container.scrollTop = this._container.scrollHeight;
        if (sender === "ai") this._lastAiMessage = div;
        return div;
    },

    setVoiceStatus(state, text) {
        if (!this._voiceStatus || !this._voiceStatusText) return;
        this._voiceStatus.className = `voice-status voice-${state}`;
        this._voiceStatusText.textContent = text;
    },

    startTtsWait(message = "回复好了，正在合成语音...") {
        this.clearTtsWait();
        this.setVoiceStatus("synthesizing", message);
        this._ttsWaitTimer = window.setTimeout(() => {
            this.setVoiceStatus("blocked", "语音合成等待超时，请检查后端 TTS 或稍后重试");
            this._ttsWaitTimer = null;
        }, 45000);
    },

    clearTtsWait() {
        if (this._ttsWaitTimer) {
            window.clearTimeout(this._ttsWaitTimer);
            this._ttsWaitTimer = null;
        }
        if (this._ttsPollTimer) {
            window.clearTimeout(this._ttsPollTimer);
            this._ttsPollTimer = null;
        }
    },

    pollTtsStatus(requestId, userId, sessionId, attempt = 1) {
        if (!requestId) return;
        const query = new URLSearchParams({ user_id: userId, session_id: sessionId });
        fetch(`${this._apiBase}/tts_status/${encodeURIComponent(requestId)}?${query.toString()}`)
            .then((r) => r.json())
            .then((data) => {
                if (data.status === "ready" && data.audio_url) {
                    this._playAudio(data);
                    return;
                }
                if (data.status === "failed" || data.status === "forbidden") {
                    this.handleAudioFailed(data.message || "语音状态获取失败");
                    return;
                }
                if (attempt >= 60) {
                    this.setVoiceStatus("blocked", "语音仍未返回，请检查后端 TTS 日志或稍后重试");
                    return;
                }
                this._ttsPollTimer = window.setTimeout(
                    () => this.pollTtsStatus(requestId, userId, sessionId, attempt + 1),
                    2000,
                );
            })
            .catch(() => {
                if (attempt >= 60) {
                    this.setVoiceStatus("blocked", "语音状态查询失败，请稍后重试");
                    return;
                }
                this._ttsPollTimer = window.setTimeout(
                    () => this.pollTtsStatus(requestId, userId, sessionId, attempt + 1),
                    2000,
                );
            });
    },

    handleAudioFailed(message) {
        this.clearTtsWait();
        this.setVoiceStatus("error", message || "语音合成失败，请稍后再试");
    },

    _setAiSpeaking(isSpeaking) {
        if (!this._lastAiMessage) return;
        this._lastAiMessage.classList.toggle("speaking", isSpeaking);
    },

    send() {
        const message = this._input.value.trim();
        if (!message) return;
        if (!WS.isReady()) {
            this.setVoiceStatus("blocked", "语音通道还在连接中，请稍等一秒再发送");
            return;
        }
        this.addMessage(message, "user");
        this._input.value = "";
        this._audioReadySinceLastSend = false;

        const userId = WS.getUserId();
        const sessionId = WS.getSessionId();

        WS.emit("chat_message", { sender: "user", message, user_id: userId, session_id: sessionId });

        this.setVoiceStatus("thinking", "正在思考你的话...");
        const thinking = this.addMessage("思考中...", "ai");

        fetch(`${this._apiBase}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message, user_id: userId, session_id: sessionId }),
        })
            .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
            .then((data) => {
                this._container.removeChild(thinking);
                this.addMessage(data.response, "ai");
                this._playAudio(data);
                if (data.tts_pending) {
                    if (!this._audioReadySinceLastSend) {
                        this.startTtsWait();
                        this.pollTtsStatus(data.tts_request_id, userId, sessionId);
                    }
                } else {
                    this.clearTtsWait();
                    this.setVoiceStatus("idle", "文字回复已完成，当前没有可播放语音");
                }
                this.loadMemories();
            })
            .catch((err) => {
                console.error("对话错误:", err);
                this._container.removeChild(thinking);
                this.addMessage("抱歉，发生了错误，请稍后再试。", "ai");
                this.setVoiceStatus("error", "对话出错了，稍后再试一下");
            });
    },

    _playAudio(data) {
        if (!data.audio_url || !data.rms_data) return;
        if (!this._audioPlayer || !this._audioControl) {
            this.clearTtsWait();
            this.setVoiceStatus("error", "音频播放器未就绪，请刷新页面后重试");
            return;
        }
        this.clearTtsWait();
        this._audioReadySinceLastSend = true;
        this._currentRmsData = data.rms_data;
        const url = data.audio_url.startsWith("http")
            ? data.audio_url
            : `${this._apiBase}${data.audio_url.startsWith("/") ? "" : "/"}${data.audio_url}`;
        this._audioPlayer.src = url;
        this._audioControl.style.display = "block";
        this.setVoiceStatus("ready", "语音已生成，准备播放...");

        this._audioPlayer.onplay = () => {
            this.setVoiceStatus("speaking", "正在说话...");
            this._setAiSpeaking(true);
            this._syncMouth();
        };
        this._audioPlayer.onpause = () => {
            this.setVoiceStatus("ready", "语音已暂停，点击播放器可继续");
            this._setAiSpeaking(false);
            this._stopSync();
        };
        this._audioPlayer.onended = () => {
            this.setVoiceStatus("idle", "这句话说完了，可以继续聊");
            this._setAiSpeaking(false);
            this._stopSync();
        };

        this._audioPlayer.play().catch(() => {
            this.clearTtsWait();
            this.setVoiceStatus("blocked", "浏览器拦截了自动播放，请点击下方播放器播放语音");
            this._audioPlayer.addEventListener("play", () => {
                this.setVoiceStatus("speaking", "正在说话...");
                this._setAiSpeaking(true);
                this._syncMouth();
            }, { once: true });
        });
    },

    _syncMouth() {
        if (this._syncTimer) clearInterval(this._syncTimer);
        if (!window.Live2D || !window.Live2D.isModelAvailable() || !this._currentRmsData.length) return;

        this._syncTimer = setInterval(() => {
            const idx = Math.floor(this._audioPlayer.currentTime / this._frameDuration);
            const rms = idx < this._currentRmsData.length ? this._currentRmsData[idx] : 0;
            window.Live2D.setMouthOpen(rms);

            if (this._audioPlayer.currentTime >= this._audioPlayer.duration) {
                this._stopSync();
            }
        }, this._frameDuration * 1000);
    },

    _stopSync() {
        if (this._syncTimer) { clearInterval(this._syncTimer); this._syncTimer = null; }
        if (window.Live2D) window.Live2D.setMouthOpen(0);
        this._setAiSpeaking(false);
    },

    loadMemories() {
        fetch(`${this._apiBase}/get_memories?user_id=${encodeURIComponent(WS.getUserId())}`)
            .then((r) => r.json())
            .then((data) => {
                this._memoryList.innerHTML = "";
                if (data.memories && data.memories.length) {
                    data.memories.forEach((m) => {
                        const item = document.createElement("div");
                        item.className = "memory-item";
                        item.textContent = m.content;
                        this._memoryList.appendChild(item);
                    });
                } else {
                    this._memoryList.innerHTML = '<div class="text-center py-3 text-muted">暂无记忆</div>';
                }
            })
            .catch(() => {
                this._memoryList.innerHTML = '<div class="text-center py-3 text-danger">加载记忆失败</div>';
            });
    },

    forgetAll() {
        if (!confirm("确定要删除所有记忆吗？此操作不可撤销。")) return;
        fetch(`${this._apiBase}/forget_all`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ user_id: WS.getUserId() }),
        })
            .then((r) => r.json())
            .then((data) => {
                if (data.success) {
                    alert("所有记忆已成功删除");
                    this.loadMemories();
                    this.addMessage("✅ 已成功忘记所有记忆，现在我是一个全新的AI助手！", "ai");
                }
            });
    },

    forgetSpecific(content) {
        fetch(`${this._apiBase}/forget_specific`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ user_id: WS.getUserId(), memory_content: content }),
        })
            .then((r) => r.json())
            .then((data) => {
                if (data.success) {
                    alert(`已删除 ${data.deleted_count} 条相关记忆`);
                    document.getElementById("specificMemory").value = "";
                    this.loadMemories();
                }
            });
    },
};
