SL.dialogs = (function () {
  var ui = SL.ui, $ = ui.$;
  var sheet = $("sheet"), alertEl = $("alert"), sheetBack = null, alertBack = null, alertCb = null;

  function openSheet(title, nodes) {
    $("sheetTitle").textContent = title;
    ui.fill($("sheetBody"), nodes);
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
