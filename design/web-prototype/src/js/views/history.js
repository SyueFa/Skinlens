(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, C = SL.content, KEYS = SL.contract.KEYS, D = SL.dialogs;
  var editing = false, loading = null;

  function byId(id) { return (S.records || []).filter(function (r) { return r.id === id; })[0] || null; }
  function label(r) { return ui.fmt.day(r.takenAt) + " " + ui.fmt.time(r.takenAt); }
  function vals(r) { return KEYS.map(function (k) { return r.scores[k]; }); }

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

  function load(force) {
    if (S.records && !force) return Promise.resolve();
    if (loading) return loading;
    status("正在載入紀錄…");
    loading = SL.api.listRecords().then(SL.contract.records).then(function (r) {
      S.records = r; defaultPick(); status("");
    }, function (err) {
      if (err.status === 401) status("登入後才能查看自己的紀錄。", false, true);
      else status(err.message || "紀錄載入失敗。", true);
      throw err;
    }).then(function (v) { loading = null; return v; }, function (e) { loading = null; throw e; });
    return loading;
  }

  function chg(diff, lowerBetter) {
    if (!diff) return ["same", "持平"];
    var good = lowerBetter ? diff < 0 : diff > 0;
    return [good ? "good" : "bad", lowerBetter ? (diff < 0 ? "▼ 變淡" : "▲ 變明顯") : (diff > 0 ? "▲ 進步" : "▼ 退步")];
  }
  function pair() {
    var p = S.pick.map(byId).sort(function (a, b) { return a.takenAt - b.takenAt; });
    return [p[0], p[1]];
  }

  function summary() {
    var R = S.records || [], ok = S.pick.length === 2 && R.length >= 2;
    $("cmpBtn").setAttribute("aria-disabled", String(!ok));
    $("cmpText").textContent = ok ? "已選 2 筆：" + ui.fmt.day(pair()[0].takenAt) + " 與 " + ui.fmt.day(pair()[1].takenAt) : R.length < 2 ? "至少需要 2 筆紀錄才能比較" : "已選 " + S.pick.length + " 筆，請勾 2 筆";
    if (!ok) {
      $("dLabel").textContent = "";
      $("dVerdict").textContent = R.length < 2 ? "至少要有 2 筆紀錄才能比較" : "勾選 2 筆紀錄來比較變化";
      ui.fill($("delta"), []);
      return;
    }
    var a = pair()[0], b = pair()[1], diff = Math.round(b.overall - a.overall);
    $("dLabel").textContent = "和 " + ui.fmt.day(a.takenAt) + " 相比（" + ui.fmt.day(b.takenAt) + "）";
    $("dVerdict").textContent = diff === 0 ? "整體分數持平" : "整體" + (diff > 0 ? "進步 " : "退步 ") + Math.abs(diff) + " 分";
    var rows = KEYS.map(function (k, i) { return [C.indicators[i].name, a.scores[k], b.scores[k], b.scores[k] - a.scores[k]]; })
      .sort(function (x, y) { return Math.abs(y[3]) - Math.abs(x[3]); }).slice(0, 3);
    ui.fill($("delta"), rows.map(function (r) {
      var c = chg(r[3], false);
      return ui.mk("div", null, [ui.mk("span", { text: r[0] }), ui.mk("span", { class: "sub num", text: r[1] + " → " + r[2] }), ui.mk("span", { class: "chg " + c[0], text: c[1] })]);
    }));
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
    var same = pts.map(function (r) { return r.note === ref.note && !r.unevenLight; });
    var line = ui.mks("polyline", { class: "line", points: sc.map(function (s, i) { return same[i] ? X[i] + "," + y(s).toFixed(1) : null; }).filter(Boolean).join(" ") });
    nodes.push(line);
    pts.forEach(function (r, i) {
      var last = i === n - 1;
      nodes.push(ui.mks("circle", { class: "pt" + (last ? " last" : "") + (same[i] ? "" : " off"), cx: X[i], cy: y(sc[i]), r: last ? 6 : 4.5 }));
      nodes.push(ui.mks("text", { x: X[i], y: 186, "text-anchor": "middle" }, ui.fmt.day(r.takenAt)));
    });
    var idx = same.map(function (v, i) { return v ? i : -1; }).filter(function (i) { return i > -1; });
    var cur = idx.length ? idx[idx.length - 1] : -1, prv = idx.length > 1 ? idx[idx.length - 2] : -1;
    var off = n - idx.length, latestOff = !same[n - 1], parts = [];
    if (latestOff) parts.push("最近一次 " + sc[n - 1] + " 分" + (pts[n - 1].unevenLight ? "，拍攝時光線不均" : "，拍攝條件不同") + "，沒有納入趨勢線");
    if (cur > -1) parts.push((latestOff ? "同條件最近一次 " : "最近一次 ") + sc[cur] + " 分" + (prv > -1 ? (sc[cur] === sc[prv] ? "，和 " + ui.fmt.day(pts[prv].takenAt) + " 持平" : "，比 " + ui.fmt.day(pts[prv].takenAt) + (sc[cur] > sc[prv] ? " 高 " : " 低 ") + Math.abs(sc[cur] - sc[prv]) + " 分") : ""));
    $("chartSum").textContent = parts.join("；") + "。" + n + " 次紀錄介於 " + lo + "–" + hi + " 分" + (off ? "，空心點是條件不同的 " + off + " 筆" : "") + "。";
    c.setAttribute("aria-label", "整體分數：" + pts.map(function (r, i) { return ui.fmt.day(r.takenAt) + " " + sc[i]; }).join("、"));
    c.classList.remove("draw"); ui.fill(c, nodes);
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
    $("recCount").textContent = "全部紀錄（" + R.length + "）";
    $("recs").hidden = none; $("recEmpty").hidden = !none || !S.records;
    $("editBtn").hidden = none; $("recHint").hidden = none || editing;
    $("dVerdict").closest(".box").hidden = none;
    document.querySelector("#v-history .cmp").hidden = none;
    ui.fill($("recs"), R.map(function (r) {
      var id = "rec-" + r.id;
      var info = [ui.mk("span", { class: "grow" }, [label(r), ui.mk("small", { text: r.note })]), ui.mk("span", { class: "pts" }, [Math.round(r.overall), ui.mk("span", { text: "分" })])];
      if (editing) return ui.mk("div", { class: "row" }, [ui.mk("button", { class: "del", type: "button", "data-id": r.id, "aria-label": "刪除 " + label(r) + " 的紀錄" })].concat(info));
      return ui.mk("label", { class: "row", for: id }, [ui.mk("input", { class: "chk", type: "checkbox", id: id, "data-id": r.id, checked: S.pick.indexOf(r.id) > -1 })].concat(info));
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
    var b = e.target.closest(".del"); if (!b) return;
    var r = byId(b.dataset.id); if (!r) return;
    D.ask("刪除這筆紀錄？", label(r) + " 的分析結果會從這台裝置刪除，無法復原。", "刪除", function () {
      SL.api.deleteRecord(r.id).then(function () {
        if (S.savedRecordId === r.id) { S.savedId = null; S.savedRecordId = null; $("saveBtn").textContent = "儲存到我的紀錄"; }
        S.records = S.records.filter(function (x) { return x.id !== r.id; });
        S.pick = S.pick.filter(function (id) { return id !== r.id; });
        render();
        ui.toast("已刪除 " + label(r) + " 的紀錄");
        var next = document.querySelector("#recs .del");
        if (next) next.focus(); else if (!S.records.length) $("recEmpty").querySelector("a").focus(); else $("editBtn").focus();
      }, function (err) { ui.toast(err.message || "沒有刪除成功，請再試一次"); });
    });
  });

  $("cmpBtn").addEventListener("click", function () {
    if (S.pick.length !== 2) return;
    var a = pair()[0], b = pair()[1], oc = chg(Math.round(b.overall - a.overall), false);
    var row = function (t, x, y, c) { return ui.mk("tr", null, [ui.mk("th", { text: t }), ui.mk("td", { class: "num", text: x }), ui.mk("td", { class: "num", text: y }), ui.mk("td", null, [ui.mk("span", { class: "chg " + c[0], text: c[1] })])]); };
    D.openSheet(ui.fmt.day(a.takenAt) + " → " + ui.fmt.day(b.takenAt), [
      ui.mk("p", { class: "sub", style: "margin-bottom:12px", text: a.note + " → " + b.note }),
      ui.mk("div", { class: "tbl-wrap" }, [ui.mk("table", { class: "tbl" }, [
        ui.mk("thead", null, [ui.mk("tr", null, [ui.mk("th", { text: "指標" }), ui.mk("th", { class: "num", text: ui.fmt.day(a.takenAt) }), ui.mk("th", { class: "num", text: ui.fmt.day(b.takenAt) }), ui.mk("th", { text: "變化" })])]),
        ui.mk("tbody", null, [row("整體分數", Math.round(a.overall), Math.round(b.overall), oc)].concat(KEYS.map(function (k, i) { return row(C.indicators[i].name, a.scores[k], b.scores[k], chg(b.scores[k] - a.scores[k], false)); })))
      ])]),
      a.note !== b.note ? ui.mk("div", { class: "note" }, [ui.mk("b", { text: "光源不同" }), "兩次的拍攝光線不一樣，斑點與紅色區的差異可能來自光線，不一定是膚況改變。"]) : null
    ]);
  });

  SL.views.history = {
    enter: enter,
    invalidate: function () { S.records = null; if ($("v-history").classList.contains("active")) enter(); }
  };
})();
