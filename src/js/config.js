window.SL = window.SL || {};
SL.config = {
  apiBase: "",
  apiStyle: "flask",
  minAnalyzeMs: 5800,
  storagePrefix: "skinlens.",
  // 拍照引導的 MediaPipe (scripts/download_models.py 下載；沒有這些檔案時照時間倒數)
  pose: { lib: "js/vendor/mediapipe/vision_bundle.mjs", wasm: "js/vendor/mediapipe/wasm", model: "js/vendor/mediapipe/face_landmarker.task" }
};
