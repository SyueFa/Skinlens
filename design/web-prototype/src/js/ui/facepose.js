// 拍照引導：用 MediaPipe 在手機上即時判斷臉的角度 (yaw 正 = 使用者往自己的左邊轉；前鏡頭畫面不鏡像) 與閉眼程度。
// 程式與模型由 scripts/download_models.py 放到 js/vendor/mediapipe/；沒有這些檔案或載入失敗時 load() 回傳 false，拍照流程照時間倒數
SL.pose = (function () {
  var cfg = SL.config.pose || {}, landmarker = null, loading = null, lastTs = -1, small = null, DETECT_MAX = 640;
  function url(u) { return new URL(u, document.baseURI).href; }   // 相對於網頁，不是相對於這支 js

  function enabled() { return !!(cfg.lib && cfg.wasm && cfg.model); }

  function load() {
    if (landmarker) return Promise.resolve(true);
    if (!enabled()) return Promise.resolve(false);
    if (loading) return loading;
    loading = import(url(cfg.lib)).then(function (m) {
      return m.FilesetResolver.forVisionTasks(url(cfg.wasm)).then(function (fs) {
        var opt = function (d) { return { baseOptions: { modelAssetPath: url(cfg.model), delegate: d }, runningMode: "VIDEO", numFaces: 1,
          outputFacialTransformationMatrixes: true, outputFaceBlendshapes: true }; };
        // 只用 CPU：GPU 模式在高解析度相機 (1920×1440 以上) 拍照時會讓整個頁面卡死 (無頭 Chrome 實測)，
        // iPhone Safari 的 GPU 模式也不穩；姿勢判斷每秒十幾次就夠，CPU 足夠快
        return m.FaceLandmarker.createFromOptions(fs, opt("CPU"));
      });
    }).then(function (l) { landmarker = l; return true; }, function () { loading = null; return false; });
    return loading;
  }

  function angles(m) {
    var d = m.data, col = Math.abs(d[14]) > Math.abs(d[11]);
    var R = function (i, j) { return col ? d[j * 4 + i] : d[i * 4 + j]; }, deg = function (r) { return r * 180 / Math.PI; };
    return { yaw: deg(Math.asin(Math.max(-1, Math.min(1, -R(2, 0))))), pitch: deg(Math.atan2(R(2, 1), R(2, 2))) };
  }

  function source(v) {
    var s = DETECT_MAX / Math.max(v.videoWidth, v.videoHeight);
    if (s >= 1) return v;
    small = small || document.createElement("canvas");
    var W = Math.round(v.videoWidth * s), H = Math.round(v.videoHeight * s);
    if (small.width !== W || small.height !== H) { small.width = W; small.height = H; }
    small.getContext("2d").drawImage(v, 0, 0, W, H);
    return small;
  }

  function detect(v) {
    if (!landmarker || v.readyState < 2) return null;
    var ts = Math.max(performance.now(), lastTs + 1), r;
    lastTs = ts;
    try { r = landmarker.detectForVideo(source(v), ts); } catch (e) { return null; }
    if (!r.facialTransformationMatrixes || !r.facialTransformationMatrixes.length) return null;
    var p = angles(r.facialTransformationMatrixes[0]), bs = {};
    ((r.faceBlendshapes && r.faceBlendshapes[0] && r.faceBlendshapes[0].categories) || []).forEach(function (c) { bs[c.categoryName] = c.score; });
    // 閉眼程度 0~1：取兩眼較小的那個 (兩眼都閉才算閉眼)
    p.blink = "eyeBlinkLeft" in bs ? Math.min(bs.eyeBlinkLeft, bs.eyeBlinkRight) : null;
    return p;
  }

  return { enabled: enabled, load: load, detect: detect };
})();
