// AI 小幫手：右下角的液態玻璃球 + 聊天視窗。API 規格見 docs/規則.md §8
(function () {
  var ui = SL.ui, $ = ui.$;
  var root = $("ag"), fab = $("agFab"), panel = $("agPanel"), log = $("agLog"), input = $("agInput"), send = $("agSend");
  var orbs = root.querySelectorAll(".ag-orb");
  var busy = false, talk = [], run = 0, greeted = false, moodTimer = 0, sleepTimer = 0;
  var summarized = new Set(), lastReply = null;
  var check = $("agCheck"), ingredients = $("agIngredients"), list = $("agList"), submit = ingredients.querySelector("[type=submit]");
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
    if (page() === "report") scheduleSummary();
    else if (!panel.hidden && !busy) greet();
  });
  scheduleSummary();

  function scheduleSummary() {
    // 等 app.js 切到報告頁，模擬模式才會放入範例分析。
    if (page() !== "report" || root.classList.contains("hold") || busy) return;
    setTimeout(function () {
      if (page() !== "report") return;
      if (!summarize() && !panel.hidden && !busy) greet();
    }, 0);
  }

  // ---------- 視窗 ----------
  // 軟鍵盤可能只縮小 visualViewport，這時 90dvh 仍會延伸到鍵盤後方。
  var viewport = window.visualViewport;
  function fitPanel() {
    if (panel.hidden || !viewport) return;
    var fit = phone() && viewport.scale === 1;
    var bottom = Math.max(0, innerHeight - viewport.height - viewport.offsetTop);
    panel.style.setProperty("--ag-bottom", fit ? Math.round(bottom) + "px" : "0px");
    panel.style.setProperty("--ag-height", fit ? Math.floor(viewport.height) + "px" : "100dvh");
    panel.classList.toggle("compact", (fit ? viewport.height : innerHeight) < 440);
  }
  if (viewport) {
    viewport.addEventListener("resize", fitPanel);
    viewport.addEventListener("scroll", fitPanel);
  }
  function setOpen(o, quiet) {
    panel.hidden = !o;
    fab.setAttribute("aria-expanded", String(o));
    fab.setAttribute("aria-label", o ? "關閉小幫手" : "打開小幫手");
    if (o) {
      fitPanel();
      if (!quiet && !greeted && !busy) greet();
      if (lastReply) reveal(lastReply);
      play("hop");
    } else editList(false);
  }
  function syncSend() {
    send.disabled = busy || !input.value.trim();
    check.disabled = busy;
    submit.disabled = busy || !list.value.trim();
  }
  function reveal(node) {
    // 長回答從警示或第一行開始讀。視窗已收起時，等使用者再打開才捲動。
    if (panel.hidden || log.hidden) { lastReply = node; return; }
    lastReply = null;
    log.scrollTop = node.offsetTop - 8;
  }
  function add(node) { log.appendChild(node); reveal(node); return node; }

  // 對話還沒開始時，招呼語和建議問題跟著「有沒有報告」換
  function greet(append) {
    if (!append && (talk.length || log.querySelector(".me"))) return;
    greeted = true;
    var has = !!SL.state.analysis;
    if (!append) log.textContent = "";
    add(el("div", "ag-msg", has ? "你的分析好了，想先了解哪一項？" : "嗨，有什麼想問的？"));
    if (!append) log.appendChild(suggest(has));
  }

  function suggest(has) {
    var acts = el("div", "ag-acts");
    (has ? ["我該先改善什麼？", "分數怎麼看？", "怎麼看出有沒有進步？"] : ["這個網站怎麼用？", "怎麼拍比較準？", "照片會被存嗎？"]).forEach(function (q) {
      var b = el("button", "ag-act", q); b.type = "button";
      b.onclick = function () { ask(q); };
      acts.appendChild(b);
    });
    return acts;
  }

  function report() {
    var a = SL.state.analysis;
    return a && SL.api.agentReport ? SL.api.agentReport(a.id) : null;
  }

  // 回傳 {code, data}；逾時也涵蓋回應本文尚未讀完的情況。
  function request(path, body) {
    if (!SL.config.apiBase) {
      if (path === "/agent/chat") return fake(body);
      if (path === "/agent/summary") return fakeSummary();
      return Promise.resolve({ code: 200, data: demoTool(path, body) });
    }
    var rep = report(), user = SL.state.user;
    if (rep) body.report = rep;
    var ctl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var fallback = { code: 503, data: { error: "小幫手太久沒回應，請稍後再試。" } };
    var t, deadline = new Promise(function (resolve) {
      t = setTimeout(function () { if (ctl) ctl.abort(); resolve(fallback); }, 60000);
    });
    var response = fetch(SL.config.apiBase.replace(/\/$/, "") + path, {
      method: "POST", credentials: "include", signal: ctl && ctl.signal,
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(body, function (key, value) {
        return /^(original|preprocessed|regions_preview|overlay|overlays|save_token)$/.test(key) ? undefined : value;
      })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { code: r.status, data: j || {} }; });
    }).catch(function () { return fallback; });
    return Promise.race([response, deadline]).then(function (r) {
      clearTimeout(t);
      if (r.code === 401 && user === SL.state.user && SL.api.onUnauthorized) SL.api.onUnauthorized();
      return r;
    });
  }

  function waitReply() {
    busy = true; syncSend();
    var dots = el("div", "ag-msg ag-dots"); dots.setAttribute("aria-label", "回答中");
    for (var i = 0; i < 3; i++) dots.appendChild(el("i"));
    mood("think");
    return add(dots);
  }
  function finishReply(dots) {
    dots.remove(); busy = false; syncSend();
    if (page() === "report" && SL.state.analysis && !summarized.has(SL.state.analysis.id)) scheduleSummary();
  }
  function validReply(r) { return r.code === 200 && typeof r.data.answer === "string" && r.data.answer.trim(); }

  function summarize() {
    var a = SL.state.analysis;
    if (page() !== "report" || !a || summarized.has(a.id) || busy || root.classList.contains("hold")) return;
    summarized.add(a.id);
    if (!ingredients.hidden) editList(false);  // 換到新報告先看總結，成分草稿仍在。
    var first = !talk.length && !log.querySelector(".me");
    setOpen(true, true);
    if (first) log.textContent = "";
    var dots = waitReply(), mine = ++run;
    request("/agent/summary", {}).then(function (r) {
      if (mine !== run) return;
      finishReply(dots);
      var current = SL.state.analysis;
      if (!current || current.id !== a.id) {
        if (first && (!current || page() !== "report")) greet();
        mood("idle");
        return;
      }
      if (!validReply(r)) {
        greet(!first);
        mood("idle");
        return;
      }
      talk.push({ role: "assistant", content: r.data.answer });
      showReply(r.data, "summary", first);
    });
    return true;
  }

  function closeOnPhone() { if (phone()) setOpen(false); }

  function sourceLine(sources) {
    if (!Array.isArray(sources)) return;
    var line = el("div", "ag-sources"), count = 0;
    line.appendChild(el("span", null, "根據："));
    sources.forEach(function (s) {
      if (!s || typeof s.label !== "string" || !s.label) return;
      var node = el("span", null, s.label), href = typeof s.href === "string" ? s.href : "";
      if (s.type === "ref" && /^https?:\/\//i.test(href)) {
        node = el("a", null, s.label); node.href = href; node.target = "_blank"; node.rel = "noopener noreferrer";
      } else if (s.type === "knowledge") {
        var k = SL.content.indicators.findIndex(function (item) {
          return item.key.replace(/[A-Z]/g, function (c) { return "_" + c.toLowerCase(); }) === s.key;
        });
        if (k >= 0) {
          node = el("a", null, s.label); node.href = "#knowledge";
          node.onclick = function () {
            closeOnPhone();
            SL.state.pendingK = k;
            if (page() === "knowledge") SL.views.knowledge.enter();
          };
        }
      } else if ((s.type === "report" && SL.state.analysis && href === "#report") || (s.type === "history" && href === "#history")) {
        node = el("a", null, s.label); node.href = href; node.onclick = closeOnPhone;
      }
      count++;
      line.appendChild(node);
    });
    return count ? line : null;
  }

  // 各成分只回傳代碼，中文名稱對應後端 VERDICT_TEXT。整體結論直接顯示 verdict_text。
  var verdicts = { stop: "現在先不要用", caution: "可以用，但要注意", good: "適合你現在的狀況",
    neutral: "沒有要特別避開的成分", none: "沒有我認得的成分" };
  function verdictKey(key) { return typeof key === "string" && Object.prototype.hasOwnProperty.call(verdicts, key); }
  function strings(v) { return Array.isArray(v) ? v.filter(function (t) { return typeof t === "string" && t; }) : []; }
  function validCheck(d) {
    return verdictKey(d.verdict) && typeof d.verdict_text === "string" && d.verdict_text.trim() &&
      Array.isArray(d.items) && d.items.every(function (i) { return i && typeof i.name === "string" && verdictKey(i.verdict); });
  }
  function ingredientCard(d) {
    var card = el("div", "ag-result");
    card.appendChild(el("strong", "ag-verdict " + d.verdict, d.verdict_text));
    d.items.forEach(function (i) {
      var row = el("div", "ag-item");
      row.appendChild(el("strong", null, i.name));
      row.appendChild(el("span", "ag-verdict " + i.verdict, verdicts[i.verdict]));
      var matched = strings(i.matched);
      if (matched.length) row.appendChild(el("small", null, "成分表原文：" + matched.join("、")));
      if (typeof i.what === "string" && i.what) row.appendChild(el("p", null, i.what));
      if (typeof i.why === "string" && i.why) row.appendChild(el("p", null, i.why));
      strings(i.notes).forEach(function (t) { row.appendChild(el("p", "ag-caution", t)); });
      card.appendChild(row);
    });
    if (Number.isInteger(d.unknown) && d.unknown > 0) card.appendChild(el("p", null, "另有 " + d.unknown + " 個成分未辨識，不做判斷。"));
    var notes = strings(d.notes);
    if (notes.length) {
      var ul = el("ul");
      notes.forEach(function (t) { ul.appendChild(el("li", null, t)); });
      card.appendChild(ul);
    }
    return card;
  }

  function showReply(d, kind, first) {
    var reply = el("div", "ag-reply");
    if (typeof d.warning === "string" && d.warning) {
      var w = el("div", "ag-warn", d.warning); w.setAttribute("role", "alert"); reply.appendChild(w); mood("warn", 6000);
    } else { mood("happy", 1400); play("hop"); }
    if (kind === "ingredients") reply.appendChild(ingredientCard(d));
    reply.appendChild(el("div", "ag-msg", d.answer));
    var line = sourceLine(d.sources);
    if (line) reply.appendChild(line);
    var acts = el("div", "ag-acts");
    if (Array.isArray(d.links)) d.links.slice(0, 2).forEach(function (l) {
      if (!l || typeof l.label !== "string" || !l.label || typeof l.href !== "string" || !/^#[a-z]+$/.test(l.href)) return;
      var a = el("a", "ag-act go", l.label); a.href = l.href; a.onclick = closeOnPhone;
      acts.appendChild(a);
    });
    if (kind === "chat" && d.contact && typeof d.contact.message === "string" && d.contact.message.trim() && SL.api.capabilities.contact !== false) {
      var b = el("button", "ag-act", "幫我填聯絡表單"); b.type = "button";
      b.onclick = function () {
        if (SL.api.capabilities.contact === false) return;
        setOpen(false);
        SL.views.faq.fill(d.contact.topic, d.contact.message);
      };
      acts.appendChild(b);
    }
    if (acts.children.length) reply.appendChild(acts);
    if (first) reply.appendChild(suggest(true));
    add(reply);
  }

  function ask(q, retry, inspecting) {
    if (busy) return;
    if (!retry) log.appendChild(el("div", "ag-msg me", inspecting ? "檢查保養品成分" : q));
    var dots = waitReply(), mine = ++run;
    var body = inspecting ? { text: q } : { question: q, page: page(), history: talk.slice(-6) };
    request(inspecting ? "/agent/ingredients" : "/agent/chat", body).then(function (r) {
      if (mine !== run) return;
      finishReply(dots);
      var d = r.data;
      if (!validReply(r) || (inspecting && !validCheck(d))) {
        var retryable = r.code >= 500 || r.code === 200;
        mood(retryable ? "error" : "idle");
        var box = el("div", "ag-err", typeof d.error === "string" && d.error || "小幫手暫時無法回應，請稍後再試。");
        box.setAttribute("role", "alert");
        if (retryable) {
          var again = el("button", "ag-act", "再試一次");
          again.type = "button";
          again.onclick = function () { if (!busy) { log.focus(); box.remove(); ask(q, true, inspecting); } };
          box.appendChild(again);
        }
        add(box);
        return;
      }
      // 成分表和檢查結果不混入下一次聊天的 history。
      if (!inspecting) talk.push({ role: "user", content: q }, { role: "assistant", content: d.answer });
      else if (list.value.trim() === q) list.value = "";
      showReply(d, inspecting ? "ingredients" : "chat");
    });
  }

  function editList(open) {
    ingredients.hidden = !open;
    check.hidden = log.hidden = $("agForm").hidden = open;
    check.setAttribute("aria-expanded", String(open));
    syncSend();
    if (open) { ingredients.scrollTop = 0; list.focus(); }
  }
  check.onclick = function () { if (!busy) editList(true); };
  $("agBack").onclick = function () { editList(false); check.focus(); };
  list.addEventListener("input", syncSend);
  ingredients.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = list.value.trim();
    if (busy || !text) return;
    editList(false); log.focus();
    ask(text, false, true);
  });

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
    var f = Array.from(panel.querySelectorAll("button:not(:disabled), a[href], input, textarea, [tabindex='0']")).filter(function (n) {
      return n.getClientRects().length;
    });
    var a = f[0], z = f[f.length - 1];
    if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); }
    else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
  });
  document.addEventListener("keydown", function (e) {
    if (panel.hidden || root.classList.contains("hold") || e.isComposing) return;
    if (e.key === "Escape") setOpen(false);
    if (e.key === "Tab" && phone() && !panel.contains(e.target)) { e.preventDefault(); $("agClose").focus(); }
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
    summarized.clear(); lastReply = null; list.value = ""; editList(false);
    log.textContent = ""; mood("idle");
    if (!panel.hidden) greet();
  }

  // ---------- 沒接後端時 (直接開 index.html) 的假回答 ----------
  // 離線只預覽使用者輸入，不推測成分或看診結論。
  function demoTool(path, body) {
    if (path === "/agent/ingredients") return {
      verdict: "none", verdict_text: "示範模式，未判讀成分", items: [],
      answer: "請連上 SkinLens 服務再檢查成分。這次輸入沒有送出。"
    };
    var title = "看診摘要（示範預覽）";
    var sections = [{ title: "說明", lines: ["這是離線預覽，沒有分析結果或成分判斷。"] }];
    if (body.note) sections.push({ title: "自己的描述", lines: [body.note] });
    if (body.ingredients) sections.push({ title: "正在用的成分表", lines: [body.ingredients] });
    return { title: title, sections: sections, note_tidied: false,
      text: title + sections.map(function (s) { return "\n\n【" + s.title + "】\n" + s.lines.join("\n"); }).join("") };
  }

  function fakeSummary() {
    var a = SL.state.analysis;
    var ranked = SL.content.indicators.map(function (item) {
      return { name: item.name, score: a.indicators[item.key].score };
    }).sort(function (a, b) { return a.score - b.score; });
    var best = ranked[ranked.length - 1], worst = ranked[0];
    var answer = "（示範回答）這次分數最高的是" + best.name + "（" + best.score + " 分）。"
      + "最需要留意的是" + worst.name + "（" + worst.score + " 分）。"
      + "可以先看報告裡「" + worst.name + "」的建議。";
    return new Promise(function (ok) { setTimeout(function () { ok({ code: 200, data: { answer: answer } }); }, 650); });
  }

  function fake(body) {
    var q = body.question, has = !!SL.state.analysis;
    function r(answer, links, warning) { return { answer: answer, warning: warning || null, links: links || [] }; }
    var ans =
      /真人|客服|聯絡/.test(q) ? {
        answer: "可以，我先幫你整理成聯絡草稿。送出前可以再修改。\n（示範回答）",
        contact: { topic: "其他", message: "我的問題：" + q + "\n當時在的頁面：#" + body.page }
      } :
      /流血|變大|化膿|發燒/.test(q) ? r("會變大或流血的斑點，我沒辦法從照片判斷是什麼。看診前先不要自己擠或擦藥。", [], "這種情況請盡快看皮膚科醫師。") :
      /被存|會存|留下|隱私/.test(q) ? r("沒按儲存的話，照片和分數都不會留下。\n登入後按了儲存，才會存進你的紀錄，之後也可以自己刪掉。") :
      /怎麼拍|拍照|比較準/.test(q) ? r("先洗臉擦乾，素顏、把頭髮撥開，關掉美顏。\n面向窗戶，手機和眼睛同高就可以了。", [{ label: "前往拍照", href: "#capture" }]) :
      /紀錄|進步/.test(q) ? r("在「紀錄」頁可以看以前的結果，也可以挑兩筆來比。要用同一支手機、差不多的光線拍，比起來才準。", [{ label: "看我的紀錄", href: "#history" }]) :
      /分數/.test(q) ? r("分數是 0 到 100，越高越好。\n優良、輕微、中等、明顯、嚴重，每 20 分一級。") :
      /網站|怎麼用/.test(q) ? r("先拍照或上傳一張正面照，等分析完就會看到六項分數和建議。想留紀錄的話，登入後再按儲存。", [{ label: "前往拍照", href: "#capture" }]) :
      /改善|保養|痘|泛紅/.test(q) ? (has ? r("先從分數最低的那一項開始，報告裡的「優先改善」有寫原因和做法。之後用同一支手機、相近光線重拍，比較才有意義。", [{ label: "看我的報告", href: "#report" }]) : r("你還沒有分析結果，我還不知道你的狀況。先拍一張，我再跟你說該從哪裡開始。", [{ label: "前往拍照", href: "#capture" }])) :
      /壞掉|503/.test(q) ? null :
      r("這個我幫不上忙，我只能回答膚況和這個網站的問題。\n（這是沒接後端時的示範回答）");
    return new Promise(function (ok) {
      setTimeout(function () { ok(ans ? { code: 200, data: ans } : { code: 503, data: { error: "小幫手還沒啟動，請稍後再試。" } }); }, 1200);
    });
  }

  SL.agent = { reset: reset, mood: mood, drag: drag, sourceLine: sourceLine,
    doctor: function (body) { return request("/agent/doctor", body); } };
  wake();
})();
