(function () {
  var ui = SL.ui, $ = ui.$, root = document.documentElement;
  var VIEWS = ["home", "capture", "analyzing", "report", "history", "knowledge", "faq", "login", "account"];
  var NAV = { home: "home", capture: "home", analyzing: "home", report: "home", history: "history", knowledge: "knowledge", faq: "faq", contact: "faq", login: "account", account: "account" };
  var TITLES = { home: "SkinLens", capture: "拍照", analyzing: "分析中", report: "分析報告", history: "我的紀錄", knowledge: "指標百科", faq: "問題與聯絡", contact: "問題與聯絡", login: "登入", account: "帳號" };

  var mb = $("menuBtn"), menu = $("menu");
  function setMenu(o) { menu.classList.toggle("open", o); mb.setAttribute("aria-expanded", String(o)); if (o) requestAnimationFrame(placeTheme); }
  mb.addEventListener("click", function (e) { e.stopPropagation(); setMenu(!menu.classList.contains("open")); });
  document.addEventListener("click", function (e) { if (!menu.contains(e.target)) setMenu(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });

  var bars = Array.prototype.map.call(document.querySelectorAll(".tabbar, .links"), function (el) { return { el: el, thumb: el.querySelector(".tab-thumb"), shown: false }; });
  function placeTab() {
    bars.forEach(function (b) {
      var a = b.el.querySelector('[aria-current="page"]'), t = b.thumb;
      if (!a || !a.offsetWidth) { t.classList.remove("on"); b.shown = false; return; }
      if (!b.shown) t.classList.add("instant");
      t.style.width = a.offsetWidth + "px";
      t.style.transform = "translateX(" + a.offsetLeft + "px)";
      t.classList.add("on");
      if (!b.shown) { void t.offsetWidth; t.classList.remove("instant"); b.shown = true; }
    });
  }
  addEventListener("resize", placeTab);

  function stagger(view) {
    view.querySelectorAll(".stagger").forEach(function (g) { Array.prototype.forEach.call(g.children, function (c, i) { c.style.setProperty("--i", i); }); });
  }

  var booted = false, last = null;
  function show() {
    var key = (location.hash || "#home").slice(1);
    if (!NAV[key] || (NAV[key] === "account" && !SL.account.supported)) key = "home";
    if (last === "login" && key !== "login") SL.state.after = null;
    if (key === "login" && !SL.state.after && last && ["login", "account", "capture", "analyzing"].indexOf(last) < 0) SL.state.after = "#" + last;
    last = key;
    var v = key === "contact" ? "faq" : key;
    ui.clearTimers(); setMenu(false); SL.dialogs.dismissAll();
    SL.views.capture.stop();
    if (v === "home" || v === "capture") SL.views.capture.release();
    VIEWS.forEach(function (k) { $("v-" + k).classList.toggle("active", k === v); });
    document.body.classList.toggle("inner", v !== "home");
    document.body.classList.toggle("flow", v === "capture" || v === "analyzing");
    document.title = key === "home" ? "SkinLens" : TITLES[key] + " · SkinLens";
    document.querySelectorAll("[data-nav]").forEach(function (a) {
      if (a.dataset.nav === NAV[key]) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    placeTab();
    stagger($("v-" + v));
    if (key === "contact") requestAnimationFrame(function () { $("contact").scrollIntoView({ behavior: ui.motionOK ? "smooth" : "auto", block: "start" }); });
    else window.scrollTo(0, 0);
    if (v === "home") SL.visuals.sizeMq();
    var view = SL.views[v];
    if (view && view.enter) view.enter();
    if (booted) {
      var h1 = $("v-" + v).querySelector("h1");
      if (h1 && !$("v-" + v).contains(document.activeElement)) { h1.setAttribute("tabindex", "-1"); h1.focus({ preventScroll: true }); }
    }
    booted = true;
  }

  var THEME_KEY = SL.config.storagePrefix + "theme.v1", hostTheme = root.getAttribute("data-theme");
  function syncBar(k) {
    document.querySelectorAll('meta[name="theme-color"]').forEach(function (m) {
      if (!m.dataset.orig) m.dataset.orig = m.getAttribute("content");
      m.setAttribute("content", k === "dark" ? "#000000" : k === "light" ? "#f2f2f7" : m.dataset.orig);
    });
  }
  function applyTheme(k) {
    syncBar(k);
    if (k === "light" || k === "dark") root.setAttribute("data-theme", k);
    else if (hostTheme) root.setAttribute("data-theme", hostTheme);
    else root.removeAttribute("data-theme");
    try { localStorage.setItem(THEME_KEY, k); } catch (e) {}
  }
  var placeTheme = ui.seg($("themeSeg"), applyTheme);
  (function () {
    var k = "auto"; try { k = localStorage.getItem(THEME_KEY) || "auto"; } catch (e) {}
    if (["auto", "light", "dark"].indexOf(k) < 0) k = "auto";
    $("themeSeg").querySelectorAll("button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.k === k)); });
    if (k !== "auto") applyTheme(k);
  })();

  $("resetBtn").hidden = !SL.api.capabilities.resetDemo;
  $("resetBtn").addEventListener("click", function () {
    setMenu(false);
    SL.dialogs.ask("重設範例資料？", "你儲存的紀錄會被刪除，刪掉的範例紀錄會恢復成原本的 4 筆。這個動作無法復原。", "重設", function () {
      SL.api.resetDemo().then(function () {
        SL.state.pick = [];
        SL.state.savedId = null; SL.state.savedRecordId = null;
        $("saveBtn").textContent = "儲存到我的紀錄";
        SL.views.history.invalidate();
        ui.toast("已重設範例資料");
      }, function (err) { ui.toast(err.message || "沒有重設成功，請再試一次"); });
    });
  });

  $("skip").addEventListener("click", function () {
    var h = document.querySelector(".view.active h1"); if (!h) return;
    h.setAttribute("tabindex", "-1"); h.focus();
  });

  addEventListener("hashchange", show);
  var k0 = (location.hash || "").slice(1);
  if (NAV[k0] === "account" || k0 === "history") SL.account.ready.then(show); else show();
})();
