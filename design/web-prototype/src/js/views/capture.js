(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, STEPS = SL.content.steps, TICK = 1100, stream = null, busy = false, seq = 0;

  function stop() {
    seq++;
    busy = false; $("capStart").removeAttribute("aria-disabled");
    if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    var v = $("capVideo"); v.srcObject = null; v.hidden = true;
    document.querySelector(".cam").classList.remove("live");
  }

  function open(run) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return Promise.reject(new Error("unsupported"));
    return navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 1280 } }, audio: false }).then(function (s) {
      if (run !== seq) { s.getTracks().forEach(function (t) { t.stop(); }); throw new Error("stale"); }
      stream = s;
      var v = $("capVideo"); v.srcObject = s; v.hidden = false;
      document.querySelector(".cam").classList.add("live");
      return v.play().catch(function () {});
    });
  }

  function snap() {
    var v = $("capVideo");
    if (!stream || !v.videoWidth) return Promise.resolve(null);
    var c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight;
    c.getContext("2d").drawImage(v, 0, 0);
    return new Promise(function (r) { c.toBlob(function (b) { r(b ? new File([b], "capture.jpg", { type: "image/jpeg" }) : null); }, "image/jpeg", .92); });
  }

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
    var face = $("capFace"), ring = $("capRing"), cnt = $("capCount"), live = $("capLive"), dots = $("capDots").children;
    $("capStart").hidden = true;
    $("capVoice").textContent = "語音引導中 · 震動提示";
    function step(i) {
      if (id !== seq) return;
      if (i >= STEPS.length) {
        cnt.textContent = "✓"; $("capTitle").textContent = "拍攝完成"; $("capSub").textContent = "正在上傳照片";
        live.textContent = "拍攝完成，正在上傳照片";
        stop();
        ui.later(function () { location.hash = "#analyzing"; }, 1200);
        return;
      }
      var st = STEPS[i];
      $("capStep").textContent = "步驟 " + (i + 1) + " / 4";
      $("capTitle").textContent = st.t; $("capSub").textContent = st.s;
      live.textContent = "步驟 " + (i + 1) + "：" + st.t + "。" + st.s;
      face.className = "face" + (st.f ? " " + st.f : "");
      Array.prototype.forEach.call(dots, function (d, k) { d.classList.toggle("on", k <= i); });
      cnt.textContent = "";
      if (i === 0 && innerWidth < 900) $("capTitle").scrollIntoView({ behavior: ui.motionOK ? "smooth" : "auto", block: "center" });
      ui.later(function () {
        var n = 3;
        (function count() {
          cnt.textContent = n; cnt.classList.remove("pop"); void cnt.offsetWidth; cnt.classList.add("pop");
          ui.later(function () {
            n--;
            if (n > 0) count();
            else {
              cnt.textContent = "✓"; ring.classList.remove("ok"); void ring.offsetWidth; ring.classList.add("ok");
              var shot = cam ? snap().then(function (f) {
                if (!f || id !== seq) return;
                if (i === 0) S.photo = { file: f, url: URL.createObjectURL(f), source: "camera", mirror: true, frames: {} };
                else if (S.photo) S.photo.frames[STEPS[i].key] = f;
              }) : Promise.resolve();
              shot.then(function () { if (id === seq) ui.later(function () { ring.classList.remove("ok"); step(i + 1); }, 800); });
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
