const Live2D = (() => {
    let _model = null;
    let _app = null;
    let _loaded = false;
    let _defaultScale = 1;
    let _defaultPosition = { x: 0, y: 0 };

    const VIEWPORT_W = 350;
    const VIEWPORT_H = 400;
    const TOP_MARGIN = 10;

    function isModelAvailable() { return _loaded && _model !== null; }

    function showNotification(msg) {
        const el = document.getElementById("notification");
        el.textContent = msg;
        el.classList.add("show");
        setTimeout(() => el.classList.remove("show"), 1500);
    }

    function updateDebug() {
        const debug = document.getElementById("debugInfo");
        const st = _loaded ? "已加载" : "未加载";
        const ex = _model ? "存在" : "不存在";
        const sc = _model ? `缩放: ${_model.scale.x.toFixed(2)}` : "无缩放";
        const ps = _model ? `位置: (${_model.x.toFixed(0)}, ${_model.y.toFixed(0)})` : "无位置";
        debug.textContent = `模型状态: ${st} | ${ex} | ${sc} | ${ps}`;
    }

    setInterval(() => {
        if (_model && !_loaded) {
            _loaded = true;
            document.getElementById("live2dStatus").className = "status-indicator status-online";
            document.getElementById("live2dStatusText").textContent = "虚拟角色已就绪";
            document.getElementById("live2dPlaceholder").style.display = "none";
        }
        updateDebug();
    }, 200);

    async function loadModel(modelPath) {
        const overlay = document.getElementById("loadingOverlay");
        const placeholder = document.getElementById("live2dPlaceholder");
        const canvas = document.getElementById("live2d-canvas");

        overlay.style.display = "flex";
        placeholder.textContent = "正在加载模型...";
        showNotification("正在加载模型...");
        _loaded = false;

        if (!_app) {
            _app = new PIXI.Application({
                view: canvas,
                autoStart: true,
                transparent: true,
                width: VIEWPORT_W,
                height: VIEWPORT_H,
                backgroundAlpha: 0,
            });
        }

        if (_model) {
            _app.stage.removeChild(_model);
            _model.destroy();
            _model = null;
        }

        const { Live2DModel } = PIXI.live2d;
        _model = await Live2DModel.from(modelPath, {
            autoUpdate: true,
            autoFocus: true,
            motionPreload: PIXI.live2d.MotionPreloadStrategy.NONE,
        });

        const maxH = VIEWPORT_H - TOP_MARGIN;
        _defaultScale = Math.min(Math.max(maxH / _model.height, 0.1), 0.5);
        _model.scale.set(_defaultScale);
        _model.anchor.set(0.5, 0);
        _defaultPosition.x = VIEWPORT_W / 2;
        _defaultPosition.y = TOP_MARGIN;
        _model.position.set(_defaultPosition.x, _defaultPosition.y);

        _app.stage.addChild(_model);
        _loaded = true;
        document.getElementById("live2dStatus").className = "status-indicator status-online";
        document.getElementById("live2dStatusText").textContent = "虚拟角色已就绪";
        placeholder.style.display = "none";
        overlay.style.display = "none";

        setupInteractions(_model);
        showNotification("模型加载成功");
    }

    function setupInteractions(model) {
        model.interactive = true;
        model.buttonMode = true;
        model.hitArea = new PIXI.Rectangle(
            -model.width * model.anchor.x * model.scale.x,
            -model.height * model.anchor.y * model.scale.y,
            model.width * model.scale.x,
            model.height * model.scale.y
        );
        const origAlpha = model.alpha;
        model.on("pointerover", () => { model.alpha = 0.9; });
        model.on("pointerout", () => { model.alpha = origAlpha; });
        model.on("hit", () => { triggerRandomMotion(); WS.emit("trigger_animation", { type: "random" }); });
    }

    function triggerRandomMotion() {
        if (!isModelAvailable()) return;
        const groups = _model.motionGroups || {};
        const all = Object.values(groups).flat();
        if (all.length) {
            const m = all[Math.floor(Math.random() * all.length)];
            _model.motion(m.group, m.index);
        } else {
            const s = _model.scale.x;
            _model.scale.set(s * 1.1);
            setTimeout(() => _model.scale.set(s), 300);
        }
    }

    function scaleModel(amt) {
        if (!isModelAvailable()) return;
        const maxH = VIEWPORT_H - TOP_MARGIN;
        let ns = Math.min(Math.max(_model.scale.x + amt, 0.1), maxH / _model.height);
        _model.scale.set(ns);
        _model.position.y = TOP_MARGIN;
        _model.position.x = VIEWPORT_W / 2;
    }

    function resetPosition() {
        if (!isModelAvailable()) return;
        _model.scale.set(_defaultScale);
        _model.position.set(_defaultPosition.x, _defaultPosition.y);
    }

    function reloadModel(modelPath) {
        const overlay = document.getElementById("loadingOverlay");
        overlay.style.display = "flex";
        showNotification("正在重新加载模型...");
        loadModel(modelPath).catch(() => {
            overlay.style.display = "none";
            showNotification("重新加载失败");
        });
    }

    function triggerRandomAnimation() { triggerRandomMotion(); }

    function setMouthOpen(val) {
        if (!isModelAvailable()) return;
        _model.internalModel.coreModel.setParameterValueById("ParamMouthOpenY", val, 0.5);
    }

    function handleMessageForAnimation(data) {
        if (!isModelAvailable()) return;
        const msg = (data.message || "").toLowerCase();
        const resp = (data.response || "").toLowerCase();
        if (msg.length > 30 || resp.length > 50 ||
            /你好|嗨|hello|hi|再见|拜拜|bye/.test(msg)) {
            triggerRandomMotion();
        }
    }

    return {
        loadModel,
        reloadModel,
        scaleModel,
        resetPosition,
        triggerRandomAnimation,
        setMouthOpen,
        isModelAvailable,
        handleMessageForAnimation,
    };
})();
