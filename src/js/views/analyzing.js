(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, TASKS = SL.content.tasks, seq = 0;

  function render(i) {
    ui.fill($("anTasks"), TASKS.map(function (t, k) {
      return ui.mk("div", { class: "task " + (k < i ? "done" : k === i ? "now" : "") }, [
        ui.mk("span", { class: "d", "aria-hidden": "true", text: k < i ? "✓" : "" }),
        ui.mk("div", null, [ui.mk("b", { text: t[0] }), ui.mk("small", { text: t[1] })])
      ]);
    }));
    $("anBar").style.width = (i / TASKS.length * 100) + "%";
    $("anLive").textContent = i < TASKS.length ? "步驟 " + (i + 1) + " / " + TASKS.length + "：" + TASKS[i][0] : "分析完成";
  }

  function enter() {
    var run = ++seq, i = 0, t0 = Date.now(), scan = document.querySelector(".scan");
    scan.style.backgroundImage = S.photo ? 'url("' + S.photo.url + '")' : "";
    scan.classList.toggle("photo", !!S.photo);
    scan.classList.toggle("mirror", !!(S.photo && S.photo.mirror));
    $("anLive").textContent = "";
    $("anErr").hidden = true; $("anBody").hidden = false;
    $("anBar").style.width = "0"; render(0);
    (function next() { ui.later(function () { if (i < TASKS.length - 1) { i++; render(i); next(); } }, 1150); })();

    SL.api.analyze({ source: S.photo ? S.photo.source : "camera", file: S.photo && S.photo.file, frames: S.photo && S.photo.frames })
      .then(SL.contract.analysis)
      .then(function (a) {
        var rest = Math.max(0, SL.config.minAnalyzeMs - (Date.now() - t0));
        setTimeout(function () {
          if (run !== seq || location.hash !== "#analyzing") return;
          S.analysis = a;
          render(TASKS.length);
          ui.later(function () { location.hash = "#report"; }, 600);
        }, rest);
      }, function (err) {
        if (run !== seq || location.hash !== "#analyzing") return;
        ui.clearTimers();
        $("anBody").hidden = true; $("anErr").hidden = false;
        $("anErrMsg").textContent = err.message || "請再試一次。";
        $("anLive").textContent = "分析沒有完成：" + $("anErrMsg").textContent;
        $("anRetry").focus();
      });
  }

  $("anRetry").addEventListener("click", enter);
  SL.views.analyzing = { enter: enter };
})();
