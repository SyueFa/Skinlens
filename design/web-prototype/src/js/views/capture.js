(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, STEPS = SL.content.steps, TICK = 1100, stream = null, busy = false, seq = 0;

  // 語音、嗶聲、震動提示 (閉眼時靠聲音知道拍好了)；不支援的瀏覽器就安靜地略過
  var audio = null;
  function beep(freq, ms) {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === "suspended") audio.resume();
      var o = audio.createOscillator(), g = audio.createGain();
      o.frequency.value = freq; g.gain.value = 0.15;
      o.connect(g); g.connect(audio.destination);
      o.start(); o.stop(audio.currentTime + ms / 1000);
    } catch (e) {}
  }
  function say(text) {
    try {
      if (!window.speechSynthesis) return;
      speechSynthesis.cancel();
      var u = new SpeechSynthesisUtterance(text);
      u.lang = "zh-TW"; u.rate = 1.05;
      speechSynthesis.speak(u);
    } catch (e) {}
  }
  function buzz(ms) { try { if (navigator.vibrate) navigator.vibrate(ms); } catch (e) {} }

  function stop() {
    seq++;
    stopFrames();
    try { if (window.speechSynthesis) speechSynthesis.cancel(); } catch (e) {}
    busy = false; $("capStart").removeAttribute("aria-disabled");
    if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    var v = $("capVideo"); v.srcObject = null; v.hidden = true;
    document.querySelector(".cam").classList.remove("live");
  }

  // 拍照品質：跟鏡頭要最高解析度；支援的瀏覽器 (Android Chrome)
  // 用真正的拍照功能拿感光元件完整解析度，不支援 (iPhone Safari) 才用影片畫面。毛孔、紋理要越清楚越好
  var VIDEO_IDEAL = { width: { ideal: 4096 }, height: { ideal: 3072 } }, VIDEO_FALLBACK = { width: { ideal: 1920 }, height: { ideal: 1440 } };
  var STILL_MAX_SIDE = 4096, FRAME_MAX_SIDE = 1280, PHOTO_TIMEOUT_MS = 4000;
  var BURST = 3, BURST_GAP_MS = 400;                      // 閉眼連拍 3 張，後端每張各自分析、取中位數
  var FRAME_START_MS = 1000, FRAME_EVERY_MS = 600;        // 睜眼那步：等自動曝光穩定 1 秒，之後每 0.6 秒抓一張 (眼白校色)
  var photoCap = null, photoOff = false, frameTimer = 0;

  function open(run) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return Promise.reject(new Error("unsupported"));
    function ask(c) { return navigator.mediaDevices.getUserMedia({ video: Object.assign({ facingMode: "user" }, c), audio: false }); }
    return ask(VIDEO_IDEAL).catch(function (e) { if (e && e.name === "OverconstrainedError") return ask(VIDEO_FALLBACK); throw e; }).then(function (s) {
      if (run !== seq) { s.getTracks().forEach(function (t) { t.stop(); }); throw new Error("stale"); }
      stream = s; photoCap = null; photoOff = false;
      var v = $("capVideo"); v.srcObject = s; v.hidden = false;
      document.querySelector(".cam").classList.add("live");
      return v.play().catch(function () {});
    });
  }

  // 每張照片怎麼拍的 (photo = 真正拍照 / video = 影片畫面) 與解析度，送給後端記錄 (同 Flask 網站的 capture 欄位)
  function tag(f, method, w, h) {
    var v = $("capVideo");
    f.slCapture = { method: method, w: w, h: h };
    f.slVideo = { w: v.videoWidth, h: v.videoHeight };      // 相機畫面本身的解析度
    return f;
  }

  function timeout(p, ms) { return Promise.race([p, new Promise(function (_, rej) { setTimeout(function () { rej(new Error("timeout")); }, ms); })]); }
  function delay(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  // 影片畫面 (不鏡像，存真實方向)，最長邊不超過 maxSide
  function grab(maxSide, q) {
    var v = $("capVideo");
    if (!stream || !v.videoWidth) return Promise.resolve(null);
    var k = Math.min(1, maxSide / Math.max(v.videoWidth, v.videoHeight)), c = document.createElement("canvas");
    c.width = Math.round(v.videoWidth * k); c.height = Math.round(v.videoHeight * k);
    c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
    return new Promise(function (r) { c.toBlob(function (b) { r(b ? tag(new File([b], "capture.jpg", { type: "image/jpeg" }), "video", c.width, c.height) : null); }, "image/jpeg", q); });
  }

  // 真正拍照：方向和影片畫面不同、或沒有比影片畫面清楚時不用 (避免後端找不到臉)；失敗一次就改用影片畫面
  function takePhoto() {
    var v = $("capVideo"), track = stream && stream.getVideoTracks()[0];
    if (photoOff || !window.ImageCapture || !track) return Promise.resolve(null);
    photoCap = photoCap || new ImageCapture(track);
    return timeout(photoCap.getPhotoCapabilities(), 1500).then(function (c) {
      return c.imageWidth && c.imageWidth.max ? { imageWidth: c.imageWidth.max, imageHeight: c.imageHeight.max } : {};
    }, function () { return {}; }).then(function (opts) {
      return timeout(photoCap.takePhoto(opts), PHOTO_TIMEOUT_MS);
    }).then(function (blob) {
      if (!blob || blob.size < 20000) return null;
      return createImageBitmap(blob).then(function (bmp) {
        var w = bmp.width, h = bmp.height; if (bmp.close) bmp.close();
        var same = (h >= w) === (v.videoHeight >= v.videoWidth);
        return same && Math.max(w, h) > Math.max(v.videoWidth, v.videoHeight) ? tag(new File([blob], "capture.jpg", { type: "image/jpeg" }), "photo", w, h) : null;
      });
    }).catch(function () { photoOff = true; photoCap = null; return null; });
  }

  function snap() { return takePhoto().then(function (f) { return f || grab(STILL_MAX_SIDE, .95); }); }

  // 連拍 n 張 (間隔 BURST_GAP_MS)
  function burst(n) {
    var out = [];
    return (function next(i) {
      return snap().then(function (f) { if (f) out.push(f); return i + 1 < n ? delay(BURST_GAP_MS).then(function () { return next(i + 1); }) : out; });
    })(0);
  }

  // 睜眼那步在背景抓影格 (後端用眼白校色)；支援的裝置鎖白平衡，睜眼影格和閉眼照片的顏色才一致
  function startFrames(list) {
    stopFrames();
    frameTimer = setTimeout(function () {
      var t = stream && stream.getVideoTracks()[0];
      try { if (t && t.getCapabilities && (t.getCapabilities().whiteBalanceMode || []).indexOf("manual") > -1) t.applyConstraints({ advanced: [{ whiteBalanceMode: "manual" }] }); } catch (e) {}
      var busyGrab = false;
      frameTimer = setInterval(function () {
        if (busyGrab) return;
        busyGrab = true;
        grab(FRAME_MAX_SIDE, .9).then(function (f) { if (f) list.push(f); busyGrab = false; });
      }, FRAME_EVERY_MS);
    }, FRAME_START_MS);
  }
  function stopFrames() { clearTimeout(frameTimer); clearInterval(frameTimer); frameTimer = 0; }

  function release() {
    stop();
    if (S.photo) { URL.revokeObjectURL(S.photo.url); S.photo = null; }
    document.querySelector(".scan").style.backgroundImage = "";
  }

  function reset() {
    release();
    $("capStep").textContent = "共 4 個步驟，約 20 秒";
    $("capTitle").textContent = "準備拍攝";
    $("capSub").textContent = "把臉放進圓框，手機和眼睛同高，準備好就按開始。";
    $("capCount").textContent = "";
    $("capFace").className = "face";
    Array.prototype.forEach.call($("capDots").children, function (d) { d.classList.remove("on"); });
    $("capStart").hidden = false;
    $("capVoice").textContent = "開始後會有語音和震動提示";
  }

  function start() {
    if (busy) return;
    beep(660, 1);   // 在按鈕事件當下啟動音效 (瀏覽器規定要有使用者操作，等相機權限之後再啟動 Safari 會擋)
    busy = true; $("capStart").setAttribute("aria-disabled", "true");
    var id = ++seq;
    open(id).then(function () { if (id === seq) run(true, id); }, function () {
      if (id !== seq) return;
      if (SL.api.capabilities.demo) { run(false, id); return; }
      $("capSub").textContent = "沒辦法開啟相機。請在瀏覽器設定允許使用相機，或改用相簿上傳。";
      ui.toast("沒辦法開啟相機，請允許相機權限或改用相簿上傳");
    }).then(function () { if (id === seq) { busy = false; $("capStart").removeAttribute("aria-disabled"); } });
  }

  function run(cam, id) {
    var openFrames = [];
    var face = $("capFace"), ring = $("capRing"), cnt = $("capCount"), live = $("capLive"), dots = $("capDots").children;
    $("capStart").hidden = true;
    $("capVoice").textContent = "語音引導中 · 震動提示";
    function step(i) {
      if (id !== seq) return;
      if (i >= STEPS.length) {
        cnt.textContent = "✓"; $("capTitle").textContent = "拍攝完成"; $("capSub").textContent = "正在上傳照片";
        live.textContent = "拍攝完成，正在上傳照片";
        beep(1320, 400); buzz(200); say("拍攝完成");
        stop();
        ui.later(function () { location.hash = "#analyzing"; }, 1200);
        return;
      }
      var st = STEPS[i];
      $("capStep").textContent = "步驟 " + (i + 1) + " / 4";
      $("capTitle").textContent = st.t; $("capSub").textContent = st.s;
      live.textContent = "步驟 " + (i + 1) + "：" + st.t + "。" + st.s;
      face.className = "face" + (st.f ? " " + st.f : "");
      say(st.t + "。" + st.s); buzz(60);
      Array.prototype.forEach.call(dots, function (d, k) { d.classList.toggle("on", k <= i); });
      cnt.textContent = "";
      if (i === 0 && innerWidth < 900) $("capTitle").scrollIntoView({ behavior: ui.motionOK ? "smooth" : "auto", block: "center" });
      if (i === 0 && cam) startFrames(openFrames);
      ui.later(function () {
        var n = 3;
        (function count() {
          cnt.textContent = n; cnt.classList.remove("pop"); void cnt.offsetWidth; cnt.classList.add("pop");
          beep(880, 120);
          ui.later(function () {
            n--;
            if (n > 0) count();
            else {
              cnt.textContent = "✓"; ring.classList.remove("ok"); void ring.offsetWidth; ring.classList.add("ok");
              if (i === 0) stopFrames();
              // 閉眼那步連拍 BURST 張；其他步驟各拍一張 (都用最高解析度)
              var shot = cam ? (STEPS[i].key === "eyesClosed" ? burst(BURST) : snap().then(function (f) { return f ? [f] : []; })).then(function (fs) {
                if (!fs.length || id !== seq) return;
                if (i === 0) S.photo = { file: fs[0], url: URL.createObjectURL(fs[0]), source: "camera", mirror: true, frames: { open: openFrames.slice() } };
                else if (S.photo && STEPS[i].key === "eyesClosed") { S.photo.frames.eyesClosed = fs[0]; S.photo.frames.bursts = fs.slice(1); }
                else if (S.photo) S.photo.frames[STEPS[i].key] = fs[0];
              }) : Promise.resolve();
              shot.then(function () {
                if (id !== seq) return;
                // 拍好了：嗶一聲；閉眼那步嗶兩聲 (畫面上寫「聽到嗶兩聲就可以睜眼」)
                beep(1320, 150); buzz(80);
                if (STEPS[i].key === "eyesClosed") setTimeout(function () { if (id === seq) beep(1320, 150); }, 250);
                ui.later(function () { ring.classList.remove("ok"); step(i + 1); }, 800);
              });
            }
          }, TICK);
        })();
      }, i === 0 ? 300 : 1400);
    }
    step(0);
  }

  $("capStart").addEventListener("click", start);
  $("upBtn").addEventListener("click", function () { $("upFile").click(); });
  $("upFile").addEventListener("change", function () {
    var f = this.files && this.files[0];
    this.value = "";
    if (!f) return;
    if (!/^image\//.test(f.type) && !/\.(heic|heif)$/i.test(f.name)) { ui.toast("請選擇照片檔（JPG、PNG 或 HEIC）"); return; }
    release();
    stop();
    S.photo = { file: f, url: URL.createObjectURL(f), source: "photo" };
    location.hash = "#analyzing";
  });

  SL.views.capture = { enter: reset, release: release, stop: stop };
})();
