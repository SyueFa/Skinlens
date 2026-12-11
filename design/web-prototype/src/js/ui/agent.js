// AI 小幫手：右下角的液態玻璃球 + 聊天視窗。API 規格見 docs/規則.md §8
(function () {
  var ui = SL.ui, $ = ui.$;
  var root = $("ag"), fab = $("agFab"), panel = $("agPanel"), log = $("agLog"), input = $("agInput"), send = $("agSend");
  var orbs = root.querySelectorAll(".ag-orb");
  var busy = false, talk = [], run = 0, greeted = false, moodTimer = 0, sleepTimer = 0;
  var MOOD_TEXT = { think: "思考中…", warn: "有需要注意的地方", error: "暫時連不上" };

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function page() { return (location.hash || "#home").slice(1) || "home"; }
  function phone() { return matchMedia("(max-width: 899px)").matches; }

  // ---------- 心情與動態 ----------
  // ms 有值：那段時間後回到 idle (思考中、出錯這種持續狀態不給 ms)
  function mood(m, ms) {
    clearTimeout(moodTimer);
    root.dataset.mood = m;
    $("agState").textContent = MOOD_TEXT[m] || "膚況、網站操作都可以問";
    if (ms) moodTimer = setTimeout(function () { mood("idle"); }, ms);
    if (m !== "sleep") wake();
  }
  // 一次性的小動作：hop 跳一下、nudge 縮一下、wobble 果凍晃、tick 核心閃一下
  function play(cls) {
    if (!ui.motionOK) return;
    orbs.forEach(function (o) { o.classList.remove(cls); void o.offsetWidth; o.classList.add(cls); });
  }
  var ONCE = { "ag-hop": "hop", "ag-nudge": "nudge", "ag-wobble": "wobble", "ag-tick": "tick" };
  orbs.forEach(function (o) { o.addEventListener("animationend", function (e) { if (ONCE[e.animationName]) o.classList.remove(ONCE[e.animationName]); }); });

  // 1 分鐘沒有任何操作就閉眼睡覺，一有操作就醒來
  function wake() {
    if (root.dataset.mood === "sleep") { root.dataset.mood = "idle"; play("wobble"); }
    clearTimeout(sleepTimer);
    sleepTimer = setTimeout(function () { if (root.dataset.mood === "idle") root.dataset.mood = "sleep"; }, 60000);
  }

  function look(x, y) {
    orbs.forEach(function (o) {
      var r = o.getBoundingClientRect(); if (!r.width) return;
      var dx = x - (r.left + r.width / 2), dy = y - (r.top + r.height / 2), d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 300) * r.width * 0.07;
      o.style.setProperty("--lx", (dx / d * k).toFixed(1) + "px");
      o.style.setProperty("--ly", (dy / d * k).toFixed(1) + "px");
    });
  }

  // 滑鼠移到球附近才算叫醒它，只是在別處移動不算
  function near(x, y) {
    var r = fab.getBoundingClientRect();
    return Math.hypot(x - r.left - r.width / 2, y - r.top - r.height / 2) < 200;
  }

  // ---------- 彈力拖動 ----------
  // 只能拉離原位約半徑 1.5 倍，離原點越遠阻力越大 (像 iOS 捲動到底的橡皮筋)；放開後像彈簧一樣彈回原位
  function drag(orb, moodRoot) {
    var id = null, sx = 0, sy = 0, x = 0, y = 0, vx = 0, vy = 0, moved = false, raf = 0;
    function draw(stretch) {
      var a = Math.atan2(y, x) * 180 / Math.PI, s = Math.min(.22, stretch);
      orb.style.transform = x || y ? "translate(" + x.toFixed(1) + "px," + y.toFixed(1) + "px) rotate(" + a + "deg) scale(" + (1 + s) + "," + (1 - s * .8) + ") rotate(" + -a + "deg)" : "";
    }
    orb.addEventListener("pointerdown", function (e) {
      if (e.button || id !== null) return;
      id = e.pointerId; sx = e.clientX; sy = e.clientY; moved = false;
      cancelAnimationFrame(raf); x = y = vx = vy = 0; draw(0);
      orb.setPointerCapture(id);
      orb.classList.add("squish");
    });
    orb.addEventListener("pointermove", function (e) {
      if (e.pointerId !== id) return;
      var dx = e.clientX - sx, dy = e.clientY - sy, d = Math.hypot(dx, dy);
      if (!moved && d < 6) return;
      if (!moved) { moved = true; orb.classList.remove("squish"); moodRoot.classList.add("drag"); }
      if (!ui.motionOK) return;
      var max = orb.offsetWidth * .75, k = max * (1 - 1 / (d * .8 / max + 1)) / (d || 1);   // 半徑 × 1.5 = 寬度 × 0.75，永遠到不了
      x = dx * k; y = dy * k;
      draw(Math.hypot(x, y) / max * .2);
    });
    function up(e) {
      if (e.pointerId !== id) return;
      id = null; orb.classList.remove("squish");
      if (!moved) { play("nudge"); return; }
      orb.dataset.dragged = "1";                                     // 這次放開不算點擊
      setTimeout(function () { delete orb.dataset.dragged; }, 0);
      moodRoot.classList.remove("drag");
      var last = performance.now();
      (function spring(now) {
        var dt = Math.min(.032, (now - last) / 1000); last = now;
        vx += (-520 * x - 13 * vx) * dt; vy += (-520 * y - 13 * vy) * dt;
        x += vx * dt; y += vy * dt;
        if (Math.abs(x) + Math.abs(y) < .3 && Math.abs(vx) + Math.abs(vy) < 6) { x = y = 0; draw(0); orb.classList.remove("wobble"); void orb.offsetWidth; orb.classList.add("wobble"); return; }
        draw(Math.hypot(vx, vy) / 4000);
        raf = requestAnimationFrame(spring);
      })(last);
    }
    orb.addEventListener("pointerup", up);
    orb.addEventListener("pointercancel", up);
  }
  drag(fab, root);

  if (ui.motionOK) {
    var px = 0, py = 0, queued = false;
    document.addEventListener("pointermove", function (e) {
      if (e.pointerType !== "mouse") return;
      px = e.clientX; py = e.clientY;
      if (!queued) { queued = true; requestAnimationFrame(function () { queued = false; look(px, py); if (near(px, py)) wake(); }); }
    }, { passive: true });
    // 網站上任何點擊：看向點的地方並縮一下 (點小幫手自己不算)
    document.addEventListener("pointerdown", function (e) {
      wake();
      if (root.contains(e.target)) return;
      look(e.clientX, e.clientY); play("nudge");
    }, { passive: true, capture: true });
    var lastY = scrollY, scrollTimer = 0;
    addEventListener("scroll", function () {
      var dy = scrollY - lastY; lastY = scrollY;
      orbs.forEach(function (o) { o.style.setProperty("--ly", (dy > 0 ? 3 : -3) + "px"); });
      clearTimeout(scrollTimer);
      scrollTimer = setTimeout(function () { orbs.forEach(function (o) { o.style.setProperty("--ly", "0px"); }); }, 300);
      wake();
    }, { passive: true });
  }
  document.addEventListener("keydown", wake);
  // 換頁跳一下；分析完進到報告頁開心一下
  addEventListener("hashchange", function () {
    if (page() === "report" && SL.state.analysis && root.dataset.mood !== "think") mood("happy", 1600);
    play("hop");
    if (!panel.hidden && !busy) greet();
  });

  // ---------- 視窗 ----------
  function setOpen(o) {
    panel.hidden = !o;
    fab.setAttribute("aria-expanded", String(o));
    fab.setAttribute("aria-label", o ? "關閉小幫手" : "打開小幫手");
    if (o) { if (!greeted) greet(); log.scrollTop = log.scrollHeight; play("hop"); }
  }
  function syncSend() { send.disabled = busy || !input.value.trim(); }
  function add(node) { log.appendChild(node); log.scrollTop = log.scrollHeight; return node; }

  // 對話還沒開始時，招呼語和建議問題跟著「有沒有報告」換
  function greet() {
    if (talk.length) return;
    greeted = true;
    var has = !!SL.state.analysis;
    log.textContent = "";
    add(el("div", "ag-msg", has ? "你的分析好了，想先了解哪一項？" : "嗨，有什麼想問的？"));
    var acts = add(el("div", "ag-acts"));
    (has ? ["我該先改善什麼？", "分數怎麼看？", "怎麼看出有沒有進步？"] : ["這個網站怎麼用？", "怎麼拍比較準？", "照片會被存嗎？"]).forEach(function (q) {
      var b = el("button", "ag-act", q); b.type = "button";
      b.onclick = function () { ask(q); };
      acts.appendChild(b);
    });
  }

  function report() {
    var a = SL.state.analysis;
    return a && SL.api.agentReport ? SL.api.agentReport(a.id) : null;
  }

  // 回傳 {code, data}；連不上或超過 60 秒都當成 503
  function chat(body) {
    if (!SL.config.apiBase) return fake(body);
    var ctl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var t = setTimeout(function () { if (ctl) ctl.abort(); }, 60000);
    return fetch(SL.config.apiBase.replace(/\/$/, "") + "/agent/chat", {
      method: "POST", credentials: "include", signal: ctl && ctl.signal,
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { code: r.status, data: j || {} }; });
    }, function () {
      return { code: 503, data: { error: "小幫手太久沒回應，請稍後再試。" } };
    }).then(function (r) { clearTimeout(t); return r; });
  }

  function ask(q, retry) {
    if (busy) return;
    busy = true; syncSend();
    if (!retry) add(el("div", "ag-msg me", q));
    var dots = el("div", "ag-msg ag-dots"); dots.setAttribute("aria-label", "回答中");
    for (var i = 0; i < 3; i++) dots.appendChild(el("i"));
    add(dots);
    mood("think");
    var body = { question: q, page: page(), history: talk.slice(-6) }, rep = report();
    if (rep) body.report = rep;
    var mine = ++run;
    chat(body).then(function (r) {
      if (mine !== run) return;                                      // 已經清空 (例如登出)，舊回答不要顯示
      dots.remove(); busy = false; syncSend();
      var d = r.data;
      if (r.code !== 200 || typeof d.answer !== "string") {
        mood("error");
        var box = add(el("div", "ag-err", d.error || "小幫手暫時無法回應，請稍後再試。"));
        if (r.code !== 400) {
          var acts = el("div", "ag-acts"), again = el("button", "ag-act", "再試一次");
          again.type = "button"; again.style.marginTop = "8px";
          again.onclick = function () { if (busy) return; box.remove(); ask(q, true); };
          acts.appendChild(again); box.appendChild(acts); log.scrollTop = log.scrollHeight;
        } else setTimeout(function () { if (root.dataset.mood === "error") mood("idle"); }, 2500);
        return;
      }
      talk.push({ role: "user", content: q }, { role: "assistant", content: d.answer });
      if (d.warning) { var w = el("div", "ag-warn", d.warning); w.setAttribute("role", "alert"); add(w); mood("warn", 6000); }
      else { mood("happy", 1400); play("hop"); }
      add(el("div", "ag-msg", d.answer));                            // textContent：回答一律當純文字
      if (d.links && d.links.length) {
        var links = el("div", "ag-acts");
        d.links.slice(0, 2).forEach(function (l) {
          if (!/^#[a-z]+$/.test(l.href || "")) return;
          var a = el("a", "ag-act go", l.label); a.href = l.href;
          a.onclick = function () { if (phone()) setOpen(false); };   // 手機上視窗幾乎滿版，跳頁時先收起來，對話保留
          links.appendChild(a);
        });
        if (links.children.length) add(links);
      }
    });
  }

  // 手機先聚焦「關閉」：焦點留在視窗內，又不會自動叫出鍵盤
  fab.onclick = function () { if (fab.dataset.dragged || root.classList.contains("hold")) return; var o = panel.hidden; setOpen(o); if (o) (phone() ? $("agClose") : input).focus(); };

  // 紀錄面板或確認視窗開著時先收起小幫手，避免兩個視窗疊在一起搶焦點，也不會拿錯報告來問
  ["sheet", "alert"].forEach(function (id) {
    var d = $(id);
    if (!d || typeof MutationObserver === "undefined") return;
    new MutationObserver(function () {
      var on = ["sheet", "alert"].some(function (k) { return $(k) && !$(k).hidden; });
      root.classList.toggle("hold", on);
      if (on && !panel.hidden) setOpen(false);
    }).observe(d, { attributes: true, attributeFilter: ["hidden"] });
  });
  $("agClose").onclick = function () { setOpen(false); fab.focus(); };
  panel.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !e.isComposing) { e.stopPropagation(); $("agClose").click(); return; }
    if (e.key !== "Tab" || !phone()) return;                         // 手機上視窗幾乎滿版，Tab 只在視窗裡繞
    var f = panel.querySelectorAll("button:not(:disabled), a[href], input"), a = f[0], z = f[f.length - 1];
    if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); }
    else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
  });
  input.addEventListener("input", function () {
    syncSend();
    if (busy) return;
    if (input.value.trim()) { if (root.dataset.mood !== "listen") mood("listen"); play("tick"); }
    else mood("idle");
  });
  input.addEventListener("blur", function () { if (root.dataset.mood === "listen") mood("idle"); });
  input.addEventListener("keydown", function (e) { if (e.key === "Enter" && (e.isComposing || e.keyCode === 229)) e.preventDefault(); }); // 注音選字的 Enter 不送出
  $("agForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var q = input.value.trim();
    if (!q || busy) return;
    input.value = ""; ask(q);
  });

  // 登出時清空對話 (account.js 呼叫)
  function reset() {
    run++; busy = false; talk = []; greeted = false; input.value = ""; syncSend();
    log.textContent = ""; mood("idle");
    if (!panel.hidden) greet();
  }

  // ---------- 沒接後端時 (直接開 index.html) 的假回答 ----------
  function fake(body) {
    var q = body.question, has = !!SL.state.analysis;
    function r(answer, links, warning) { return { answer: answer, warning: warning || null, links: links || [] }; }
    var ans =
      /流血|變大|化膿|發燒/.test(q) ? r("會變大或流血的斑點，我沒辦法從照片判斷是什麼。看診前先不要自己擠或擦藥。", [], "這種情況請盡快看皮膚科醫師。") :
      /被存|會存|留下|隱私/.test(q) ? r("沒按儲存的話，照片和分數都不會留下。\n登入後按了儲存，才會存進你的紀錄，之後也可以自己刪掉。") :
      /怎麼拍|拍照|比較準/.test(q) ? r("先洗臉擦乾，素顏、把頭髮撥開，關掉美顏。\n面向窗戶，手機和眼睛同高就可以了。", [{ label: "前往拍照", href: "#capture" }]) :
      /紀錄|進步/.test(q) ? r("在「紀錄」頁可以看以前的結果，也可以挑兩筆來比。要用同一支手機、差不多的光線拍，比起來才準。", [{ label: "看我的紀錄", href: "#history" }]) :
      /分數/.test(q) ? r("分數是 0 到 100，越高越好。\n優良、輕微、中等、明顯、嚴重，每 20 分一級。") :
      /網站|怎麼用/.test(q) ? r("先拍照或上傳一張正面照，等分析完就會看到六項分數和建議。想留紀錄的話，登入後再按儲存。", [{ label: "前往拍照", href: "#capture" }]) :
      /改善|保養|痘|泛紅/.test(q) ? (has ? r("先從分數最低的那一項開始，報告裡的「優先改善」有寫原因和做法。持續 8 到 12 週，再用同一支手機拍一次。", [{ label: "看我的報告", href: "#report" }]) : r("你還沒有分析結果，我還不知道你的狀況。先拍一張，我再跟你說該從哪裡開始。", [{ label: "前往拍照", href: "#capture" }])) :
      /壞掉|503/.test(q) ? null :
      r("這個我幫不上忙，我只能回答膚況和這個網站的問題。\n（這是沒接後端時的示範回答）");
    return new Promise(function (ok) {
      setTimeout(function () { ok(ans ? { code: 200, data: ans } : { code: 503, data: { error: "小幫手還沒啟動，請稍後再試。" } }); }, 1200);
    });
  }

  SL.agent = { reset: reset, mood: mood, drag: drag };
  wake();
})();
