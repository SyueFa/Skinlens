SL.dialogs = (function () {
  var ui = SL.ui, $ = ui.$;
  var sheet = $("sheet"), alertEl = $("alert"), sheetBack = null, alertBack = null, alertCb = null;

  function openSheet(title, nodes) {
    $("sheetTitle").textContent = title;
    ui.fill($("sheetBody"), nodes);
    $("sheetBody").scrollTop = 0; $("sheetBody").classList.remove("scrolled");
    sheetBack = document.activeElement;
    sheet.hidden = false;
    requestAnimationFrame(function () { requestAnimationFrame(function () { sheet.classList.add("open"); sheet.querySelector(".x").focus(); }); });
  }
  function closeSheet(now) {
    if (sheet.hidden) return;
    sheet.classList.remove("open");
    if (now === true) { sheet.hidden = true; return; }
    setTimeout(function () { sheet.hidden = true; if (sheetBack) sheetBack.focus(); }, ui.motionOK ? 380 : 0);
  }
  sheet.addEventListener("click", function (e) { if (e.target.closest("[data-close]")) closeSheet(); });

  $("sheetBody").addEventListener("scroll", function () { this.classList.toggle("scrolled", this.scrollTop > 0); }, { passive: true });
  var panel = sheet.querySelector(".sheet"), body = $("sheetBody"), bg = sheet.querySelector(".sheet-bg"), wide = matchMedia("(min-width: 700px)"), drag = null;
  function release(close) {
    panel.style.transition = bg.style.transition = "";
    panel.style.transform = bg.style.opacity = "";
    drag = null;
    if (close) closeSheet();
  }
  panel.addEventListener("touchstart", function (e) {
    if (wide.matches || e.touches.length > 1) { drag = null; return; }
    var t = e.touches[0];
    drag = { x: t.clientX, y: t.clientY, ok: body.scrollTop <= 0 || !!e.target.closest(".grab, .top"), on: false, dy: 0, v: 0, ly: t.clientY, lt: e.timeStamp };
  }, { passive: true });
  panel.addEventListener("touchmove", function (e) {
    if (!drag) return;
    var t = e.touches[0], dx = t.clientX - drag.x, dy = t.clientY - drag.y;
    if (!drag.on) {
      if (Math.abs(dx) < 6 && Math.abs(dy) < 6) return;
      if (!drag.ok || dy <= 0 || Math.abs(dx) > Math.abs(dy)) { drag = null; return; }
      drag.on = true; drag.y = t.clientY; dy = 0;
      panel.style.transition = bg.style.transition = "none";
    }
    e.preventDefault();
    var dt = e.timeStamp - drag.lt;
    if (dt > 0) drag.v = (t.clientY - drag.ly) / dt;
    drag.ly = t.clientY; drag.lt = e.timeStamp;
    drag.dy = Math.max(0, dy);
    panel.style.transform = "translateY(" + drag.dy + "px)";
    bg.style.opacity = String(Math.max(0, 1 - drag.dy / panel.offsetHeight));
  }, { passive: false });
  function end() {
    if (!drag) return;
    if (!drag.on) { drag = null; return; }
    release(drag.dy > Math.min(140, panel.offsetHeight * .3) || drag.v > .5);
  }
  panel.addEventListener("touchend", end);
  panel.addEventListener("touchcancel", function () { if (drag && drag.on) release(false); else drag = null; });

  function ask(title, msg, ok, cb) {
    $("alertTitle").textContent = title; $("alertMsg").textContent = msg; $("alertOk").textContent = ok;
    alertCb = cb; alertBack = document.activeElement;
    alertEl.hidden = false;
    requestAnimationFrame(function () { requestAnimationFrame(function () { alertEl.classList.add("open"); $("alertCancel").focus(); }); });
  }
  function closeAlert(run) {
    if (alertEl.hidden) return;
    var cb = alertCb; alertCb = null;
    alertEl.classList.remove("open");
    setTimeout(function () {
      alertEl.hidden = true;
      if (run && cb) cb(); else if (alertBack && document.contains(alertBack)) alertBack.focus();
    }, ui.motionOK ? 220 : 0);
  }
  $("alertCancel").addEventListener("click", function () { closeAlert(false); });
  $("alertOk").addEventListener("click", function () { closeAlert(true); });

  function dismissAll() {
    closeSheet(true);
    if (!alertEl.hidden) { alertEl.classList.remove("open"); alertEl.hidden = true; alertCb = null; }
  }

  document.addEventListener("keydown", function (e) {
    var dlg = !alertEl.hidden ? alertEl : !sheet.hidden ? sheet : null;
    if (!dlg) return;
    if (e.key === "Escape") { if (dlg === alertEl) closeAlert(false); else closeSheet(); return; }
    if (e.key !== "Tab") return;
    var f = dlg.querySelectorAll("button, a[href], input, select, textarea, [tabindex]:not([tabindex='-1'])"), a = f[0], z = f[f.length - 1];
    if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); }
    else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
  });

  return { openSheet: openSheet, closeSheet: closeSheet, ask: ask, dismissAll: dismissAll };
})();
