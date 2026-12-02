SL.pose = (function () {
  var cfg = SL.config.pose || {}, landmarker = null, loading = null, lastTs = -1, small = null, DETECT_MAX = 640;

  function enabled() { return !!(cfg.lib && cfg.wasm && cfg.model); }

  function load() {
    if (landmarker) return Promise.resolve(true);
    if (!enabled()) return Promise.resolve(false);
    if (loading) return loading;
    loading = import(cfg.lib).then(function (m) {
      return m.FilesetResolver.forVisionTasks(cfg.wasm).then(function (fs) {
        var opt = function (d) { return { baseOptions: { modelAssetPath: cfg.model, delegate: d }, runningMode: "VIDEO", numFaces: 1, outputFacialTransformationMatrixes: true }; };
        return m.FaceLandmarker.createFromOptions(fs, opt("GPU")).catch(function () { return m.FaceLandmarker.createFromOptions(fs, opt("CPU")); });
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
    return r.facialTransformationMatrixes && r.facialTransformationMatrixes.length ? angles(r.facialTransformationMatrixes[0]) : null;
  }

  return { enabled: enabled, load: load, detect: detect };
})();
