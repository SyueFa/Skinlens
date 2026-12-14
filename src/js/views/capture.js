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
  // 真人錄音 (audio/*.mp3)：句子 → 檔名。有錄音就播錄音，沒有或載入失敗就用手機的文字轉語音
  // 用 Web Audio 播 (和嗶聲同一個 AudioContext)：按「開始」時已經解鎖，iPhone 之後播放也不會被擋
  var CLIPS = {
    "看著鏡頭。把臉放進圓框，手機和眼睛同高": "step-front",
    "請閉上眼睛。保持不動，聽到「嗶」兩聲就可以睜眼": "step-closed",
    "慢慢把頭轉向左邊。停在圓框左側，等倒數結束": "step-left",
    "慢慢把頭轉向右邊。停在圓框右側，等倒數結束": "step-right",
    "把臉放進圓框裡": "hint-face-in", "臉往左轉一點": "hint-face-left", "臉往右轉一點": "hint-face-right",
    "手機舉高到眼睛的高度": "hint-phone-up", "手機放低到眼睛的高度": "hint-phone-down", "張開眼睛看鏡頭": "hint-open-eyes",
    "臉轉回正面": "hint-face-front", "請閉上眼睛": "hint-close-eyes", "轉回來一點，鏡頭看不到臉": "hint-too-far",
    "再往左轉一點": "hint-more-left", "再往右轉一點": "hint-more-right",
    "好，保持閉眼": "ok-closed", "先照步驟拍": "fallback-timer", "拍攝結束": "done"
  };
  var clipBuf = {}, clipLoad = null, CLIP_WAIT_MS = 3000;
  function loadClips() {                     // 按「開始」時就下載 (共約 0.4 MB)，第一句通常趕得上
    if (clipLoad || !audio || !window.fetch) return clipLoad || Promise.resolve();
    clipLoad = Promise.all(Object.keys(CLIPS).map(function (text) {
      return fetch("audio/" + CLIPS[text] + ".mp3").then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.arrayBuffer();
      }).then(function (b) {
        return new Promise(function (ok, bad) { audio.decodeAudioData(b, ok, bad); });   // 舊版 Safari 只支援 callback 寫法
      }).then(function (buf) { clipBuf[text] = buf; }, function () {});
    }));
    return clipLoad;
  }
  // 手機瀏覽器 (尤其 iPhone) 規定第一次發出語音要在使用者點擊的當下，否則整段語音都會被擋：
  // 按「開始」時先講一句聽不到的話解鎖，之後等相機權限再講的提示才會出聲
  function voice() {
    if (!window.speechSynthesis) return null;
    var vs = speechSynthesis.getVoices() || [], tw = null, zh = null;
    vs.forEach(function (v) {
      var l = (v.lang || "").replace("_", "-").toLowerCase();
      if (!tw && (l === "zh-tw" || l === "cmn-hant-tw")) tw = v;
      if (!zh && (l.indexOf("zh") === 0 || l.indexOf("cmn") === 0)) zh = v;
    });
    return tw || zh;           // 手機沒有台灣中文語音時用其他中文語音；都沒有就交給瀏覽器預設
  }
  function unlockVoice() {
    try {
      if (!window.speechSynthesis) return;
      var u = new SpeechSynthesisUtterance("　");
      u.volume = 0;
      speechSynthesis.speak(u);
    } catch (e) {}
  }
  // 語音排隊：一句唸完才唸下一句，不會把前一句切掉。
  // kind = "hint" 是姿勢提醒 (每 3.5 秒會再提醒一次)：正在唸別句時就跳過，免得使用者早就做對了還在唸舊的提醒；
  // 其他 (步驟說明、狀態) 一定排隊唸完，而且新的一句進來時清掉還沒唸的舊提醒
  var talk = { q: [], busy: false, timer: 0, src: null, waiting: false };
  function speakNext() {
    if (talk.busy || talk.waiting || !talk.q.length) return;
    if (clipLoad && !talk.loaded) {          // 錄音還在下載：等它 (最多 3 秒)，免得前幾句是手機語音、後面才是錄音
      talk.waiting = true;
      Promise.race([clipLoad, new Promise(function (r) { setTimeout(r, CLIP_WAIT_MS); })]).then(function () {
        talk.loaded = true; talk.waiting = false; speakNext();
      });
      return;
    }
    var item = talk.q.shift(), u, v = voice(), finished = false, buf = clipBuf[item.text];
    talk.busy = true;
    function done() {
      if (finished) return;
      finished = true; clearTimeout(talk.timer); talk.busy = false; talk.src = null; speakNext();
    }
    if (buf && audio) {
      try {
        if (audio.state === "suspended") audio.resume();
        var src = audio.createBufferSource();
        src.buffer = buf; src.connect(audio.destination); src.onended = done;
        talk.src = src;
        talk.timer = setTimeout(done, buf.duration * 1000 + 1500);   // 保險：onended 沒觸發也會接下一句
        src.start();
        return;
      } catch (e) { talk.src = null; }       // 播不了就改用手機語音
    }
    try {
      u = new SpeechSynthesisUtterance(item.text);
      u.lang = v ? v.lang : "zh-TW"; u.rate = 1.05;
      if (v) u.voice = v;
      u.onend = u.onerror = done;
      // 有些瀏覽器偶爾不會通知唸完：依句子長度給保險時間，時間到就接著唸下一句
      talk.timer = setTimeout(done, 2000 + item.text.length * 400);
      speechSynthesis.speak(u);
    } catch (e) { done(); }
  }
  function say(text, kind) {
    if (!text || (!window.speechSynthesis && !(audio && CLIPS[text]))) return;
    if (kind === "hint" && (talk.busy || talk.q.length)) return;
    if (kind !== "hint") talk.q = talk.q.filter(function (i) { return i.kind !== "hint"; });
    if (talk.q.some(function (i) { return i.text === text; })) return;
    talk.q.push({ text: text, kind: kind || "" });
    speakNext();
  }
  function hush() {                          // 停止拍照：清空排隊、切掉正在唸的
    talk.q = []; clearTimeout(talk.timer); talk.busy = false;
    if (talk.src) { try { talk.src.onended = null; talk.src.stop(); } catch (e) {} talk.src = null; }
    try { if (window.speechSynthesis) speechSynthesis.cancel(); } catch (e) {}
  }
  function buzz(ms) { try { if (navigator.vibrate) navigator.vibrate(ms); } catch (e) {} }

  function stop() {
    seq++;
    stopFrames();
    hush();
    busy = false; $("capStart").removeAttribute("aria-disabled");
    if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    var v = $("capVideo"); v.srcObject = null; v.hidden = true;
    document.querySelector(".cam").classList.remove("live");
  }

  // 拍照品質：跟鏡頭要最高解析度；支援的瀏覽器 (Android Chrome)
  // 用真正的拍照功能拿感光元件完整解析度，不支援 (iPhone Safari) 才用影片畫面。毛孔、紋理要越清楚越好
  var VIDEO_IDEAL = { width: { ideal: 4096 }, height: { ideal: 3072 } }, VIDEO_FALLBACK = { width: { ideal: 1920 }, height: { ideal: 1440 } };
  var STILL_MAX_SIDE = 4096, FRAME_MAX_SIDE = 1280, PHOTO_TIMEOUT_MS = 4000, BURST_TIMEOUT_MS = 1000, photoOpts = null;
  var BURST = 3, BURST_GAP_MS = 400;                      // 閉眼連拍 3 張，後端每張各自分析、取中位數
  var FRAME_START_MS = 1000, FRAME_EVERY_MS = 600;        // 睜眼那步：等自動曝光穩定 1 秒，之後每 0.6 秒抓一張 (眼白校色)
  var photoCap = null, photoOff = false, frameTimer = 0;

  var ARC = function (a) { return a >= 315 || a < 45 ? "front" : a < 135 ? "right" : a < 225 ? "eyesClosed" : "left"; };
  ui.fill($("capTicks"), Array.apply(null, Array(72)).map(function (_, i) {
    var a = i * 5, r = a * Math.PI / 180, s = Math.sin(r), c = -Math.cos(r);
    return ui.mks("line", { class: "t-" + ARC(a), style: "--i:" + i, x1: (s * 86).toFixed(2), y1: (c * 86).toFixed(2), x2: (s * 97).toFixed(2), y2: (c * 97).toFixed(2) });
  }));
  var POSE_OK = { yaw: 10, pitch: 12 }, SIDE_MIN_YAW = 25, poseRaf = 0;
  // 閉眼門檻：MediaPipe 兩眼閉眼程度都 ≥ 0.5 (FFHQ 3,000 張：睜眼 99% 在 0.48 以下，閉眼約 0.63~0.73)
  var EYES_CLOSED = 0.5, CLOSED_MAX_YAW = 15;
  // 做對了才倒數：姿勢維持 HOLD_MS 才開始；等超過 WAIT_MAX_MS 還沒做對就照時間拍 (不會卡住)
  var HOLD_MS = 600, WAIT_MAX_MS = 15000, LOAD_MAX_MS = 8000, NAG_MS = 3500;
  var pose = { state: "off", last: null };    // state：off 照時間倒數 / loading 載入中 / on 偵測中；last：最近一次判斷
  function judge(st, p) {
    if (st.key === "eyesClosed") {
      if (!p) return { ok: false, hint: "把臉放進圓框裡" };
      if (p.blink == null) return { ok: true, hint: "✓ 位置 OK" };
      if (Math.abs(p.yaw) > CLOSED_MAX_YAW) return { ok: false, hint: "臉轉回正面" };
      return p.blink >= EYES_CLOSED ? { ok: true, hint: "✓ 已閉眼" } : { ok: false, hint: "請閉上眼睛" };
    }
    if (st.key === "left" || st.key === "right") {
      if (!p) return { ok: false, hint: "轉回來一點，鏡頭看不到臉", fill: 0 };
      var y = st.key === "left" ? p.yaw : -p.yaw, dir = st.key === "left" ? "左" : "右";
      return { ok: y >= SIDE_MIN_YAW, hint: y >= SIDE_MIN_YAW ? "✓ 角度 OK" : "再往" + dir + "轉一點", fill: Math.max(0, Math.min(1, y / SIDE_MIN_YAW)) };
    }
    if (!p) return { ok: false, hint: "把臉放進圓框裡" };
    if (p.yaw < -POSE_OK.yaw) return { ok: false, hint: "臉往左轉一點" };
    if (p.yaw > POSE_OK.yaw) return { ok: false, hint: "臉往右轉一點" };
    if (p.pitch < -POSE_OK.pitch) return { ok: false, hint: "手機舉高到眼睛的高度" };
    if (p.pitch > POSE_OK.pitch) return { ok: false, hint: "手機放低到眼睛的高度" };
    if (p.blink != null && p.blink >= EYES_CLOSED) return { ok: false, hint: "張開眼睛看鏡頭" };
    return { ok: true, hint: "✓ 位置與角度 OK" };
  }
  function track(id, cur) {
    var chip = $("capChip"), last = 0, arcs = {};
    ["left", "right"].forEach(function (k) {
      var t = Array.prototype.slice.call($("capTicks").querySelectorAll(".t-" + k));
      arcs[k] = k === "left" ? t.reverse() : t;
    });
    cancelAnimationFrame(poseRaf);
    (function tick(now) {
      if (id !== seq) { chip.textContent = "✓ 位置與角度 OK"; chip.classList.remove("warn"); return; }
      poseRaf = requestAnimationFrame(tick);
      if (now - last < 66) return;
      last = now;
      var st = cur(); if (!st) return;
      var r = judge(st, SL.pose.detect($("capVideo")));
      pose.last = { key: st.key, ok: r.ok, hint: r.hint };
      chip.textContent = r.hint; chip.classList.toggle("warn", !r.ok);
      if (arcs[st.key]) arcs[st.key].forEach(function (t, i) { t.classList.toggle("on", i < Math.round(r.fill * arcs[st.key].length)); });
    })(0);
  }

  // 等使用者做對這一步的姿勢 (維持 HOLD_MS)。沒有偵測 (照時間倒數) 時馬上回傳。
  // 閉眼或轉頭時看不到畫面，所以姿勢不對超過 NAG_MS 就用語音提醒
  function waitPose(st, id) {
    return new Promise(function (done) {
      var t0 = Date.now(), okSince = 0, nagAt = t0 + NAG_MS;
      (function poll() {
        if (id !== seq) return;
        if (pose.state === "loading" && Date.now() - t0 < LOAD_MAX_MS) { ui.later(poll, 100); return; }
        if (pose.state !== "on") { done("timer"); return; }
        var r = pose.last && pose.last.key === st.key ? pose.last : null, now = Date.now();
        if (r && r.ok) {
          if (!okSince) okSince = now;
          if (now - okSince >= HOLD_MS) { done("ok"); return; }
        } else {
          okSince = 0;
          if (now - t0 > WAIT_MAX_MS) { done("timeout"); return; }
          if (r && now >= nagAt) { say(r.hint.replace(/^✓\s*/, ""), "hint"); nagAt = now + NAG_MS; }
        }
        ui.later(poll, 66);
      })();
    });
  }
  // 倒數中姿勢跑掉了嗎 (只在偵測中判斷；照時間倒數時一律當作沒跑掉)
  function poseLost(st) { return pose.state === "on" && pose.last && pose.last.key === st.key && !pose.last.ok; }

  function faceState(st, done) {
    $("capFace").setAttribute("class", ["face", "run", st.f, "at-" + st.key].concat(done.map(function (k) { return "ok-" + k; })).filter(Boolean).join(" "));
  }

  function open(run) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return Promise.reject(new Error("unsupported"));
    function ask(c) { return navigator.mediaDevices.getUserMedia({ video: Object.assign({ facingMode: "user" }, c), audio: false }); }
    return ask(VIDEO_IDEAL).catch(function (e) { if (e && e.name === "OverconstrainedError") return ask(VIDEO_FALLBACK); throw e; }).then(function (s) {
      if (run !== seq) { s.getTracks().forEach(function (t) { t.stop(); }); throw new Error("stale"); }
      stream = s; photoCap = null; photoOff = false; photoOpts = null;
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
  function takePhoto(limit) {
    var v = $("capVideo"), track = stream && stream.getVideoTracks()[0];
    if (photoOff || !window.ImageCapture || !track) return Promise.resolve(null);
    photoCap = photoCap || new ImageCapture(track);
    return (photoOpts ? Promise.resolve(photoOpts) : timeout(photoCap.getPhotoCapabilities(), 1500).then(function (c) {
      return c.imageWidth && c.imageWidth.max ? { imageWidth: c.imageWidth.max, imageHeight: c.imageHeight.max } : {};
    }, function () { return {}; }).then(function (o) { return (photoOpts = o); })).then(function (opts) {
      return timeout(photoCap.takePhoto(opts), limit || PHOTO_TIMEOUT_MS);
    }).then(function (blob) {
      if (!blob || blob.size < 20000) return null;
      return createImageBitmap(blob, { imageOrientation: "from-image" }).then(function (bmp) {
        var w = bmp.width, h = bmp.height; if (bmp.close) bmp.close();
        var same = (h >= w) === (v.videoHeight >= v.videoWidth);
        return same && Math.max(w, h) > Math.max(v.videoWidth, v.videoHeight) ? tag(new File([blob], "capture." + ({ "image/png": "png", "image/webp": "webp" }[blob.type] || "jpg"), { type: blob.type || "image/jpeg" }), "photo", w, h) : null;
      });
    }).catch(function () { photoOff = true; photoCap = null; return null; });
  }

  function snap(limit) { return takePhoto(limit).then(function (f) { return f || grab(STILL_MAX_SIDE, .95); }); }

  // 連拍 n 張 (間隔 BURST_GAP_MS)
  function burst(n) {
    var out = [];
    return (function next(i) {
      return snap(BURST_TIMEOUT_MS).then(function (f) { if (f) out.push(f); return i + 1 < n ? delay(BURST_GAP_MS).then(function () { return next(i + 1); }) : out; });
    })(0);
  }

  // 睜眼那步在背景抓影格 (後端用眼白校色)；支援的裝置鎖白平衡，睜眼影格和閉眼照片的顏色才一致
  var frameRun = 0;
  function startFrames(list) {
    stopFrames();
    var run = frameRun;
    frameTimer = setTimeout(function () {
      var t = stream && stream.getVideoTracks()[0];
      try { if (t && t.getCapabilities && (t.getCapabilities().whiteBalanceMode || []).indexOf("manual") > -1) t.applyConstraints({ advanced: [{ whiteBalanceMode: "manual" }] }).catch(function () {}); } catch (e) {}
      var busyGrab = false;
      frameTimer = setInterval(function () {
        if (busyGrab) return;
        busyGrab = true;
        grab(FRAME_MAX_SIDE, .9).then(function (f) { if (f && run === frameRun) list.push(f); busyGrab = false; });
      }, FRAME_EVERY_MS);
    }, FRAME_START_MS);
  }
  function stopFrames() { frameRun++; clearTimeout(frameTimer); clearInterval(frameTimer); frameTimer = 0; }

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
    $("capTicks").querySelectorAll(".on").forEach(function (t) { t.classList.remove("on"); });
    Array.prototype.forEach.call($("capDots").children, function (d) { d.classList.remove("on"); });
    $("capStart").hidden = false;
    $("capVoice").textContent = "開始後會有語音和震動提示";
  }

  function start() {
    if (busy) return;
    beep(660, 1);   // 在按鈕事件當下啟動音效 (瀏覽器規定要有使用者操作，等相機權限之後再啟動 Safari 會擋)
    unlockVoice();  // 語音也一樣要在按鈕事件當下解鎖
    loadClips();    // 下載真人錄音 (beep 已經建立 AudioContext)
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
    var face = $("capFace"), cnt = $("capCount"), live = $("capLive"), dots = $("capDots").children, done = [], now = null;
    var shots = { source: "camera", mirror: true, frames: {} };
    pose.state = cam && SL.pose.enabled() ? "loading" : "off"; pose.last = null;
    if (cam) SL.pose.load().then(function (ok) {
      if (id !== seq) return;
      pose.state = ok ? "on" : "off";
      if (ok) track(id, function () { return now; });
    });
    $("capStart").hidden = true;
    $("capVoice").textContent = "語音引導中 · 震動提示";
    function step(i) {
      if (id !== seq) return;
      if (i >= STEPS.length) {
        now = null;
        if (cam && !shots.file && openFrames.length) shots.file = openFrames[openFrames.length - 1];
        if (cam && !shots.file && shots.frames.eyesClosed) shots.file = shots.frames.eyesClosed;
        if (cam && !shots.file) {
          stop(); face.className = "face";
          $("capTitle").textContent = "沒有拍到正臉"; $("capSub").textContent = "請確認臉在圓框內、光線充足，再按一次開始。";
          live.textContent = "沒有拍到正臉，請重新拍攝"; cnt.textContent = "";
          $("capStart").hidden = false; ui.toast("沒有拍到正臉，請重新拍攝");
          return;
        }
        if (cam) { shots.url = URL.createObjectURL(shots.file); S.photo = shots; }
        face.classList.add("all");
        cnt.textContent = "✓"; $("capTitle").textContent = "拍攝完成"; $("capSub").textContent = "正在上傳照片";
        live.textContent = "拍攝完成，正在上傳照片";
        beep(1320, 400); buzz(200);
        stop();               // stop() 會切掉正在講的語音，所以「拍攝結束」要在它之後講
        say("拍攝結束");
        ui.later(function () { location.hash = "#analyzing"; }, 1200);
        return;
      }
      var st = STEPS[i]; now = st;
      $("capStep").textContent = "步驟 " + (i + 1) + " / 4";
      $("capTitle").textContent = st.t; $("capSub").textContent = st.s;
      live.textContent = "步驟 " + (i + 1) + "：" + st.t + "。" + st.s;
      faceState(st, done);
      say(st.t + "。" + st.s); buzz(60);
      Array.prototype.forEach.call(dots, function (d, k) { d.classList.toggle("on", k <= i); });
      cnt.textContent = "";
      if (i === 0 && innerWidth < 900) document.querySelector(".cam").scrollIntoView({ behavior: ui.motionOK ? "smooth" : "auto", block: "start" });
      if (i === 0 && cam) startFrames(openFrames);
      var waited = false;
      function ready() {
        cnt.textContent = "";
        waitPose(st, id).then(function (how) {
          if (id !== seq) return;
          if (how === "ok" && st.key === "eyesClosed") say("好，保持閉眼");
          else if (how === "timeout" && !waited) say("先照步驟拍");
          if (how === "timeout") waited = true;     // 等太久就照時間拍完這一步，不再檢查姿勢
          countdown();
        });
      }
      function countdown() {
        var n = 3;
        (function count() {
          if (!waited && poseLost(st)) { say(pose.last.hint.replace(/^✓\s*/, ""), "hint"); ready(); return; }
          cnt.textContent = n; cnt.classList.remove("pop"); void cnt.offsetWidth; cnt.classList.add("pop");
          beep(880, 120);
          ui.later(function () {
            if (id !== seq) return;
            if (!waited && poseLost(st)) { say(pose.last.hint.replace(/^✓\s*/, ""), "hint"); ready(); return; }
            n--;
            if (n > 0) count();
            else {
              cnt.textContent = "✓"; done.push(st.key); face.classList.add("ok-" + st.key);
              if (i === 0) stopFrames();
              // 閉眼那步連拍 BURST 張；其他步驟各拍一張 (都用最高解析度)
              var shot = cam ? (STEPS[i].key === "eyesClosed" ? burst(BURST) : snap().then(function (f) { return f ? [f] : []; })).then(function (fs) {
                if (id !== seq) return;
                if (i === 0) shots.frames.open = openFrames.slice();
                if (!fs.length) return;
                if (i === 0) shots.file = fs[0];
                else if (STEPS[i].key === "eyesClosed") { shots.frames.eyesClosed = fs[0]; shots.frames.bursts = fs.slice(1); }
                else shots.frames[STEPS[i].key] = fs[0];
              }) : Promise.resolve();
              shot.then(function () {
                if (id !== seq) return;
                // 拍好了：嗶一聲；閉眼那步嗶兩聲 (畫面上寫「聽到嗶兩聲就可以睜眼」)
                beep(1320, 150); buzz(80);
                if (STEPS[i].key === "eyesClosed") ui.later(function () { if (id === seq) beep(1320, 150); }, 250);
                ui.later(function () { step(i + 1); }, 800);
              });
            }
          }, TICK);
        })();
      }
      ui.later(function () { if (id === seq) ready(); }, i === 0 ? 300 : 1400);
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
    S.photo = { file: f, url: URL.createObjectURL(f), source: "photo" };
    location.hash = "#analyzing";
  });

  SL.views.capture = { enter: reset, release: release, stop: stop };
})();
