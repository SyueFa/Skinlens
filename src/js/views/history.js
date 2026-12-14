(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, C = SL.content, KEYS = SL.contract.KEYS, D = SL.dialogs;
  var editing = false, loading = null, gen = 0;

  function byId(id) { return (S.records || []).filter(function (r) { return r.id === id; })[0] || null; }
  function stamp(r, o) { return ui.fmt.day(r.takenAt) + (o && ui.fmt.day(o.takenAt) === ui.fmt.day(r.takenAt) ? " " + ui.fmt.time(r.takenAt) : ""); }
  function label(r) { return ui.fmt.day(r.takenAt) + " " + ui.fmt.time(r.takenAt); }

  function status(msg, retry, login) {
    var el = $("recStatus");
    el.hidden = !msg;
    var act = login ? ui.mk("a", { class: "txt-btn", href: "#login", text: "登入" })
      : retry ? ui.mk("button", { class: "txt-btn", type: "button", id: "recRetry", text: "再試一次" }) : null;
    ui.fill(el, msg ? [msg, act] : []);
  }

  function defaultPick() {
    var r = S.records, ids = r.map(function (x) { return x.id; });
    S.pick = S.pick.filter(function (id) { return ids.indexOf(id) > -1; });
    if (S.pick.length === 2 || r.length < 2) return;
    S.pick = ids.indexOf("s4") > -1 && ids.indexOf("s2") > -1 && !r.some(function (x) { return !/^s\d$/.test(x.id); }) ? ["s4", "s2"] : [r[0].id, r[1].id];
  }

  function stale() { return $("v-history").classList.contains("active") ? load() : undefined; }

  function load(force) {
    if (S.records && !force) return Promise.resolve();
    if (loading) return loading;
    status("正在載入紀錄…");
    var g = gen;
    loading = SL.api.listRecords().then(SL.contract.records).then(function (r) {
      if (g !== gen) return stale();
      S.records = r; defaultPick(); status("");
    }, function (err) {
      if (g !== gen) return stale();
      if (err.status === 401) status("登入後才能查看自己的紀錄。", false, true);
      else status(err.message || "紀錄載入失敗。", true);
      throw err;
    }).then(function (v) { if (g === gen) loading = null; return v; }, function (e) { if (g === gen) loading = null; throw e; });
    return loading;
  }

  function chg(diff) {
    if (!diff) return ["same", "持平"];
    return diff > 0 ? ["good", "▲ 進步"] : ["bad", "▼ 退步"];
  }
  function pair() {
    var p = S.pick.map(byId).sort(function (a, b) { return a.takenAt - b.takenAt; });
    return [p[0], p[1]];
  }

  function summary() {
    var R = S.records || [], ok = S.pick.length === 2 && R.length >= 2;
    $("cmpBtn").setAttribute("aria-disabled", String(!ok));
    $("cmpText").textContent = ok ? "已選 2 筆：" + stamp(pair()[0], pair()[1]) + " 與 " + stamp(pair()[1], pair()[0]) : R.length < 2 ? "至少需要 2 筆紀錄才能比較" : "已選 " + S.pick.length + " 筆，請勾 2 筆";
  }

  function lv(s) { return s > 80 ? 0 : s > 60 ? 1 : s > 40 ? 2 : s > 20 ? 3 : 4; }
  function detail(r) {
    var o = Math.round(r.overall), ind = {}, list = ui.mk("div", { class: "dt-ind" }), touched = false;
    list.addEventListener("click", function () { touched = true; });
    KEYS.forEach(function (k) { ind[k] = { score: r.scores[k], level: lv(r.scores[k]), absolute: r.absolute && r.absolute[k] }; });
    SL.advice.render(list, ind, null, null, "det");
    if (SL.api.getRecord) SL.api.getRecord(r.id).then(SL.contract.analysis).then(function (a) {
      if (!document.contains(list)) return;
      var qs = Array.prototype.slice.call(list.querySelectorAll(".qa-q")), fi = qs.indexOf(document.activeElement);
      var open = qs.map(function (q) { return q.getAttribute("aria-expanded"); });
      SL.advice.render(list, a.indicators, a.advice, a.priorities, "det");
      if (touched) list.querySelectorAll(".qa-q").forEach(function (q, i) { if (open[i]) q.setAttribute("aria-expanded", open[i]); });
      if (fi > -1) list.querySelectorAll(".qa-q")[fi].focus({ preventScroll: true });
    }, function () {});
    D.openSheet(ui.fmt.full(r.takenAt), [
      ui.mk("p", { class: "sub", style: "margin-bottom:14px", text: r.note }),
      ui.mk("div", { class: "dt-sum" }, [
        ui.mk("span", { class: "pts" }, [o, ui.mk("span", { text: "分" })]),
        ui.mk("span", null, [ui.mk("b", { text: "整體" + (o >= 75 ? "良好" : o >= 55 ? "中等" : "需要留意") }), ui.mk("small", { text: "分數越高越好，滿分 100" })])
      ]),
      r.unevenLight ? ui.mk("div", { class: "note" }, [ui.mk("b", { text: "光線不均" }), "這次拍攝時光線不太均勻，斑點與紅色區的分數可能偏低。"]) : null,
      list
    ]);
  }

  function chart() {
    var R = S.records || [], box = $("chart").closest(".box");
    box.hidden = !R.length;
    if (!R.length) return;
    var pts = R.slice(0, 6).reverse(), n = pts.length, X = pts.map(function (r, i) { return n === 1 ? 180 : 45 + i * 270 / (n - 1); });
    var sc = pts.map(function (r) { return Math.round(r.overall); }), lo = Math.min.apply(null, sc), hi = Math.max.apply(null, sc);
    var top = Math.min(100, Math.ceil((hi + 2) / 5) * 5), bot = Math.max(0, Math.floor((lo - 2) / 5) * 5);
    if (top - bot < 15) { bot = Math.max(0, top - 15); if (top - bot < 15) top = Math.min(100, bot + 15); }
    var y = function (s) { return 20 + (top - s) / (top - bot) * 135; }, c = $("chart"), grid = ui.mks("g", { class: "grid" }), nodes = [grid];
    for (var tv = top; tv >= bot; tv -= 5) { grid.appendChild(ui.mks("line", { x1: 30, x2: 330, y1: y(tv), y2: y(tv) })); nodes.push(ui.mks("text", { x: 0, y: y(tv) + 4 }, tv)); }
    var ref = pts.slice().reverse().filter(function (r) { return !r.unevenLight; })[0] || pts[n - 1];
    var same = pts.map(function (r) { return r.note === ref.note && r.unevenLight === ref.unevenLight; });
    var lp = sc.map(function (s, i) { return same[i] ? X[i] + "," + y(s).toFixed(1) : null; }).filter(Boolean);
    var line = lp.length > 1 ? ui.mks("polyline", { class: "line", points: lp.join(" ") }) : null;
    if (line) nodes.push(line);
    pts.forEach(function (r, i) {
      var last = i === n - 1;
      nodes.push(ui.mks("circle", { class: "pt" + (last ? " last" : "") + (same[i] ? "" : " off"), cx: X[i], cy: y(sc[i]), r: last ? 6 : 4.5 }));
      nodes.push(ui.mks("text", { x: X[i], y: 186, "text-anchor": "middle" }, pts.some(function (x) { return x !== r && ui.fmt.day(x.takenAt) === ui.fmt.day(r.takenAt); }) ? ui.fmt.time(r.takenAt) : ui.fmt.day(r.takenAt)));
    });
    var idx = same.map(function (v, i) { return v ? i : -1; }).filter(function (i) { return i > -1; });
    var cur = idx.length ? idx[idx.length - 1] : -1, prv = idx.length > 1 ? idx[idx.length - 2] : -1;
    var off = n - idx.length, latestOff = !same[n - 1], parts = [];
    if (latestOff) parts.push("最近一次 " + sc[n - 1] + " 分" + (pts[n - 1].unevenLight ? "，拍攝時光線不均" : "，拍攝條件不同") + "，沒有納入趨勢線");
    var when = function (r) { return pts.some(function (x) { return x !== r && ui.fmt.day(x.takenAt) === ui.fmt.day(r.takenAt); }) ? ui.fmt.day(r.takenAt) + " " + ui.fmt.time(r.takenAt) : ui.fmt.day(r.takenAt); };
    if (cur > -1) parts.push((latestOff ? "同條件最近一次 " : "最近一次 ") + sc[cur] + " 分" + (prv > -1 ? (sc[cur] === sc[prv] ? "，和 " + when(pts[prv]) + " 持平" : "，比 " + when(pts[prv]) + (sc[cur] > sc[prv] ? " 高 " : " 低 ") + Math.abs(sc[cur] - sc[prv]) + " 分") : ""));
    $("chartSum").textContent = parts.join("；") + "。" + n + " 次紀錄介於 " + lo + "–" + hi + " 分" + (off ? "，空心點是條件不同的 " + off + " 筆" : "") + "。";
    c.setAttribute("aria-label", "整體分數：" + pts.map(function (r, i) { return ui.fmt.day(r.takenAt) + " " + sc[i]; }).join("、"));
    c.classList.remove("draw"); ui.fill(c, nodes);
    if (!line) return;
    var len = Math.ceil(line.getTotalLength ? line.getTotalLength() : 400);
    line.style.strokeDasharray = len; c.style.setProperty("--len", len);
    void c.getBoundingClientRect(); c.classList.add("draw");
  }

  function setEditing(on) {
    editing = on;
    $("editBtn").textContent = on ? "完成" : "編輯";
    $("editBtn").setAttribute("aria-pressed", String(on));
    $("v-history").classList.toggle("editing", on);
    $("recHint").hidden = on || !(S.records || []).length;
  }

  function render() {
    var R = S.records || [], none = !R.length;
    if (none && editing) setEditing(false);
    $("recCount").textContent = S.records ? "全部紀錄（" + R.length + "）" : "全部紀錄";
    $("recs").hidden = none; $("recEmpty").hidden = !none || !S.records;
    $("editBtn").hidden = none; $("recHint").hidden = none || editing;
    document.querySelector("#v-history .cmp").hidden = none;
    ui.fill($("recs"), R.map(function (r) {
      var id = "rec-" + r.id;
      var info = [ui.mk("span", { class: "grow" }, [label(r), ui.mk("small", { text: r.note })]), ui.mk("span", { class: "pts" }, [Math.round(r.overall), ui.mk("span", { text: "分" })])];
      if (editing) return ui.mk("div", { class: "row" }, [ui.mk("button", { class: "del", type: "button", "data-id": r.id, "aria-label": "刪除 " + label(r) + " 的紀錄" })].concat(info));
      return ui.mk("div", { class: "row rec" }, [
        ui.mk("label", { class: "pick", for: id }, [ui.mk("input", { class: "chk", type: "checkbox", id: id, "data-id": r.id, checked: S.pick.indexOf(r.id) > -1, "aria-label": "選取 " + label(r) + " 來比較" })]),
        ui.mk("button", { class: "open", type: "button", "data-id": r.id, "aria-label": label(r) + "，" + Math.round(r.overall) + " 分，查看各項分數" }, info.concat(ui.mk("span", { class: "chev", "aria-hidden": "true", text: "›" })))
      ]);
    }));
    summary();
    if ($("v-history").classList.contains("active")) chart();
  }

  function enter() {
    if (editing) setEditing(false);
    if (S.records) { render(); return; }
    render();
    load().then(render, function () {});
  }

  if (SL.api.capabilities.autoSave) $("recEmpty").querySelector("p").textContent = "登入後完成一次分析，結果會自動存到這裡，就能追蹤變化。";

  $("recStatus").addEventListener("click", function (e) { if (e.target.id === "recRetry") load(true).then(render, function () {}); });
  $("editBtn").addEventListener("click", function () { setEditing(!editing); render(); });

  $("recs").addEventListener("change", function (e) {
    var c = e.target; if (!c.classList.contains("chk")) return;
    var id = c.dataset.id;
    S.pick = S.pick.filter(function (x) { return x !== id; });
    if (c.checked) {
      S.pick.push(id);
      if (S.pick.length > 2) {
        var old = S.pick.shift();
        Array.prototype.forEach.call(document.querySelectorAll("#recs .chk"), function (k) { if (k.dataset.id === old) k.checked = false; });
      }
    }
    summary();
  });

  $("recs").addEventListener("click", function (e) {
    var o = e.target.closest(".open");
    if (o) { var x = byId(o.dataset.id); if (x) detail(x); return; }
    var b = e.target.closest(".del"); if (!b || b.disabled) return;
    var r = byId(b.dataset.id); if (!r) return;
    D.ask("刪除這筆紀錄？", label(r) + " 的分析結果會刪除，無法復原。", "刪除", function () {
      b.disabled = true;
      SL.api.deleteRecord(r.id).then(function () {
        if (S.savedRecordId === r.id) { S.savedId = null; S.savedRecordId = null; }
        if (S.records) S.records = S.records.filter(function (x) { return x.id !== r.id; });
        S.pick = S.pick.filter(function (id) { return id !== r.id; });
        render();
        ui.toast("已刪除 " + label(r) + " 的紀錄");
        var next = document.querySelector("#recs .del");
        if (next) next.focus(); else if (!S.records.length) $("recEmpty").querySelector("a").focus(); else $("editBtn").focus();
      }, function (err) { b.disabled = false; if (err.status !== 401) ui.toast(err.message || "沒有刪除成功，請再試一次"); });
    });
  });

  function absChg(x, y) {
    if (!x || !y || x.unit !== y.unit) return null;
    var p = x.value ? (y.value - x.value) / x.value * 100 : (y.value ? 100 : 0);
    return { text: x.value + " → " + y.value + (x.unit === "%" ? "%" : " " + x.unit) + (x.value ? "（" + (p > 0 ? "+" : "") + Math.round(p) + "%）" : ""), noise: Math.abs(Math.round(p)) < 10 };
  }

  $("cmpBtn").addEventListener("click", function () {
    if (S.pick.length !== 2) return;
    var a = pair()[0], b = pair()[1], oc = chg(Math.round(b.overall) - Math.round(a.overall)), any = false;
    var row = function (t, x, y, m, c) { return ui.mk("tr", null, [ui.mk("th", { text: t }), ui.mk("td", { class: "num", text: x }), ui.mk("td", { class: "num", text: y }), ui.mk("td", { class: "sub", text: m || "—" }), ui.mk("td", null, [ui.mk("span", { class: "chg " + c[0], text: c[1] })])]); };
    var rows = KEYS.map(function (k, i) {
      var m = absChg(a.absolute && a.absolute[k], b.absolute && b.absolute[k]);
      if (m) any = true;
      var x = Math.round(a.scores[k]), y = Math.round(b.scores[k]);
      return row(C.indicators[i].name, x, y, m && m.text, m && m.noise ? ["same", "誤差內"] : chg(y - x));
    });
    D.openSheet(stamp(a, b) + " → " + stamp(b, a), [
      ui.mk("p", { class: "sub", style: "margin-bottom:12px", text: a.note + " → " + b.note }),
      ui.mk("div", { class: "tbl-wrap" }, [ui.mk("table", { class: "tbl" }, [
        ui.mk("thead", null, [ui.mk("tr", null, [ui.mk("th", { text: "指標" }), ui.mk("th", { class: "num", text: stamp(a, b) }), ui.mk("th", { class: "num", text: stamp(b, a) }), ui.mk("th", { text: "量測值" }), ui.mk("th", { text: "變化" })])]),
        ui.mk("tbody", null, [row("整體分數", Math.round(a.overall), Math.round(b.overall), "", oc)].concat(rows))
      ])]),
      any ? ui.mk("p", { class: "sub", style: "margin-top:10px;font-size:.7647rem", text: "量測值變化在 10% 以內標示「誤差內」：可能只是兩次拍攝的差異，不一定是膚況改變。" }) : null,
      a.note !== b.note ? ui.mk("div", { class: "note" }, [ui.mk("b", { text: "光源不同" }), "兩次的拍攝光線不一樣，斑點與紅色區的差異可能來自光線，不一定是膚況改變。"]) : null
    ]);
  });

  // 看診摘要僅保留在目前的紀錄頁，換頁、換帳號或關閉時捨棄。
  var visit = $("visit"), form = $("visitForm"), result = $("visitResult"), notice = $("visitStatus");
  var generate = form.querySelector("button"), visitRun = 0, printing = null;
  function endPrint() {
    document.body.classList.remove("printing-visit");
    if (printing) printing.remove();
    printing = null;
  }
  addEventListener("afterprint", endPrint);
  function printVisit(text) {
    endPrint();
    printing = ui.mk("pre", { class: "visit-print", text: text });
    document.body.appendChild(printing);
    document.body.classList.add("printing-visit");
    try { window.print(); }
    catch (err) { endPrint(); notice.textContent = "無法開啟列印，請改用複製。"; }
  }
  function copyVisit(text, msg) {
    function manual() {
      if (!msg.isConnected) return;
      var field = ui.mk("textarea", { readonly: true, "aria-label": "摘要全文", rows: 6 });
      field.value = text;
      ui.fill(msg, ["請手動複製以下全文。", field]);
      field.focus(); field.select();
    }
    try {
      if (!navigator.clipboard || !navigator.clipboard.writeText) { manual(); return; }
      navigator.clipboard.writeText(text).then(function () { msg.textContent = "已複製摘要"; }, manual);
    } catch (err) { manual(); }
  }
  function clearVisit() {
    visitRun++; endPrint();
    result.hidden = true; result.replaceChildren(); notice.textContent = "";
    generate.disabled = false;
  }
  function resetVisit() {
    clearVisit(); form.reset(); visit.open = false;
  }
  function validVisit(d) {
    return typeof d.title === "string" && d.title.trim() && typeof d.text === "string" && d.text.trim() &&
      Array.isArray(d.sections) && d.sections.length && d.sections.every(function (s) {
        return s && typeof s.title === "string" && Array.isArray(s.lines) && s.lines.every(function (line) { return typeof line === "string"; });
      });
  }
  function renderVisit(d) {
    var head = ui.mk("h2", { tabindex: "-1", text: d.title });
    var copy = ui.mk("button", { type: "button", class: "ag-act", text: "複製" });
    var print = ui.mk("button", { type: "button", class: "ag-act", text: "列印" });
    var msg = ui.mk("div", { role: "status", class: "visit-note" });
    copy.onclick = function () { copyVisit(d.text, msg); };
    print.onclick = function () { printVisit(d.text); };
    var sections = d.sections.map(function (s) {
      return ui.mk("section", null, [
        ui.mk("h3", { text: s.title }),
        ui.mk("ul", null, s.lines.map(function (t) { return ui.mk("li", { text: t }); }))
      ]);
    });
    ui.fill(result, [
      head,
      typeof d.warning === "string" && d.warning ? ui.mk("p", { class: "ag-warn", role: "alert", text: d.warning }) : null,
      d.note_tidied === true ? ui.mk("p", { class: "visit-check", text: "AI 整理過，給醫師前請確認" }) : null,
      ui.mk("div", { class: "ag-acts" }, [copy, print]), msg
    ].concat(sections, SL.agent.sourceLine(d.sources)));
    result.hidden = false;
    if (form.contains(document.activeElement) || document.activeElement === document.body) {
      head.focus({ preventScroll: true }); head.scrollIntoView({ block: "start" });
    }
  }
  if (!SL.config.apiBase) $("visitHint").textContent = "離線預覽只會列出你填寫的內容。請連上 SkinLens 服務取得完整摘要。";
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (generate.disabled || !visit.open) return;
    clearVisit();
    var mine = visitRun, body = {};
    var note = $("visitNote").value.trim(), ing = $("visitIngredients").value.trim();
    if (note) body.note = note;
    if (ing) body.ingredients = ing;
    generate.disabled = true;
    notice.textContent = "正在產生摘要…";
    SL.agent.doctor(body).then(function (r) {
      if (mine !== visitRun || location.hash !== "#history" || !visit.open) return;
      generate.disabled = false;
      if (r.code !== 200 || !validVisit(r.data)) {
        notice.textContent = typeof r.data.error === "string" && r.data.error || "摘要未完成，請再試一次。";
        return;
      }
      notice.textContent = "";
      renderVisit(r.data);
    });
  });
  form.addEventListener("input", function () { if (!result.hidden || notice.textContent) clearVisit(); });
  visit.addEventListener("toggle", function () { if (!visit.open) resetVisit(); });
  addEventListener("hashchange", function () { if (location.hash !== "#history" && visit.open) resetVisit(); });

  SL.views.history = {
    enter: enter,
    invalidate: function () { resetVisit(); S.records = null; loading = null; gen++; if ($("v-history").classList.contains("active")) enter(); }
  };
})();
