(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, C = SL.content, KEYS = SL.contract.KEYS;
  var MAPKEY = { spot: "spots", red: "redAreas", pore: "pores", none: null };
  var NOTE = { spots: "圈起來的是斑點", redAreas: "圈起來的是偏紅的區域", pores: "圈起來的是毛孔較明顯的位置" };
  var curMap = "spot", saving = false;

  function names(idx) { return idx.map(function (i) { return C.indicators[i].name; }).join("、"); }

  var NAME = { spots: "斑點", redAreas: "紅色區", pores: "毛孔" };
  function drawMap(k) {
    curMap = k;
    var m = $("map"), key = MAPKEY[k], a = S.analysis, src = a ? (key ? a.overlays[key] : a.photo) : null;
    m.querySelectorAll("i, img").forEach(function (x) { x.remove(); });
    m.classList.toggle("img", !!src);
    if (src) {
      m.appendChild(ui.mk("img", { src: src, alt: "" }));
      var t = key ? "標色的是偵測到的" + NAME[key] + "位置。" : "分析用的原圖。";
      $("mapNote").textContent = t;
      m.setAttribute("aria-label", "臉部照片：" + t);
      return;
    }
    var pts = key && a ? a.regions[key] : [];
    pts.forEach(function (p, i) { m.appendChild(ui.mk("i", { style: "left:" + p[0] + "%;top:" + p[1] + "%;animation-delay:" + i * 60 + "ms" })); });
    var note = key ? NOTE[key] + "，共 " + pts.length + " 處。" : "原圖，沒有標示。";
    $("mapNote").textContent = note + (key ? "只標示額頭、鼻子、兩頰，和 VISIA 的分析範圍相同。" : "");
    m.setAttribute("aria-label", "臉部示意圖：" + note);
  }
  var placeMap = ui.seg($("mapSeg"), drawMap);

  function render(a) {
    var sc = KEYS.map(function (k) { return a.indicators[k].score; });
    var order = sc.map(function (x, i) { return i; }).sort(function (x, y) { return sc[x] - sc[y]; });   // 分數越低越需要注意
    var warnN = KEYS.filter(function (k) { return a.indicators[k].level >= 3; }).length;
    var tag = a.id === "sample" ? "範例資料" : a.demo ? "示範分數" : "";
    $("repMeta").textContent = "分析報告 · " + ui.fmt.full(a.takenAt) + " · " + (a.source === "photo" ? "相簿照片" : "前鏡頭") + (tag ? "（" + tag + "）" : "");
    $("repVerdict").textContent = (a.overall >= 75 ? "良好" : a.overall >= 55 ? "中等" : "需要留意") + (warnN ? "，有 " + warnN + " 項要注意" : "，沒有明顯問題");
    ui.fill($("repDetail"), ["最需要注意：" + names(order.slice(0, 2)), ui.mk("br"), "狀況好：" + names(order.slice(4).reverse())]);
    $("gaugeVal").closest("svg").setAttribute("aria-label", "整體分數 " + a.overall + "，滿分 100");
    var side = a.lighting.brighterSide === "left" ? "畫面左側比另一側" : a.lighting.brighterSide === "right" ? "畫面右側比另一側" : "左右兩側";
    $("repWarn").hidden = !a.lighting.uneven && !a.warnings.length;
    $("repWarnTitle").textContent = a.warnings.length ? "拍攝品質提醒" : "光線不太均勻";
    ui.fill($("repWarnText"), a.warnings.length ? a.warnings.map(function (w) { return ui.mk("span", { class: "wl", text: w }); }) : [side + "亮度差約 " + a.lighting.stops + " 級，斑點與紅色區的結果可能偏高。面向窗戶重拍會更準。"]);
    ui.fill($("tiles"), KEYS.map(function (k, i) {
      var d = a.indicators[k];
      return ui.mk("button", { class: "tile", "data-k": i }, [
        ui.mk("span", { class: "hd" }, [ui.mk("span", { text: C.indicators[i].name }), ui.mk("span", { class: "badge lv" + d.level, text: C.levels[d.level] })]),
        ui.mk("span", { class: "v" }, [Math.round(d.score), ui.mk("span", { text: "分" })]),
        ui.mk("span", { class: "tr" }, [ui.mk("i", { "data-w": d.score, style: "background:var(--l" + d.level + ")" })]),
        ui.mk("small", { text: k === "pores" ? "手機照片常偏高，點開看原因" : "點開看怎麼量、準不準" })
      ]);
    }));
    if (SL.api.capabilities.autoSave && a.saved) S.savedId = a.id;
    var saved = S.savedId === a.id;
    $("saveBtn").textContent = saved ? "已存到我的紀錄 · 查看" : SL.api.capabilities.autoSave ? S.user ? "這次分析沒有存檔，重新分析一次" : "登入後分析，結果會自動存檔"
      : needLogin() ? "登入後再分析，就能存到我的紀錄" : "儲存到我的紀錄";
    $("saveBtn").hidden = a.id === "sample";
    drawMap(curMap);
  }

  function animate(target) {
    var v = $("gaugeVal"), num = $("gaugeNum"), Cc = 307.9;
    v.style.transition = "none"; v.style.strokeDashoffset = Cc; num.textContent = "0";
    document.querySelectorAll("#tiles .tr i").forEach(function (i) { i.style.transition = "none"; i.style.width = "0"; });
    requestAnimationFrame(function () {
      placeMap();
      requestAnimationFrame(function () {
        v.style.transition = ""; v.style.strokeDashoffset = Cc * (1 - target / 100);
        document.querySelectorAll("#tiles .tr i").forEach(function (i, k) { i.style.transition = ""; i.style.transitionDelay = (200 + k * 80) + "ms"; i.style.width = i.dataset.w + "%"; });
        if (!ui.motionOK) { num.textContent = target; return; }
        var t0 = performance.now();
        (function up(t) { var p = Math.min(1, (t - t0) / 1400), e = 1 - Math.pow(1 - p, 3); num.textContent = Math.round(target * e); if (p < 1 && document.body.classList.contains("inner")) requestAnimationFrame(up); else num.textContent = target; })(t0);
      });
    });
  }

  function enter() {
    if (!S.analysis) {
      if (SL.api.capabilities.sample) S.analysis = SL.contract.analysis(SL.api.sample());
      else { location.replace("#capture"); return; }
    }
    render(S.analysis);
    animate(Math.round(S.analysis.overall));
  }

  $("tiles").addEventListener("click", function (e) { var t = e.target.closest(".tile"); if (!t) return; S.pendingK = +t.dataset.k; location.hash = "#knowledge"; });

  // 接後端時要登入才能存 (存到伺服器)；模擬模式存在這台瀏覽器，不用登入
  function needLogin() { return !SL.api.capabilities.demo && !!SL.api.auth && !S.user; }

  $("saveBtn").addEventListener("click", function () {
    var a = S.analysis, btn = this;
    if (!a || saving) return;
    if (S.savedId === a.id) { location.hash = "#history"; return; }
    if (!SL.api.capabilities.autoSave && needLogin()) { S.after = "#capture"; location.hash = "#login"; return; }
    if (SL.api.capabilities.autoSave) {
      SL.account.refresh().catch(function () { return null; }).then(function (u) {
        if (u) { location.hash = "#capture"; return; }
        S.after = "#capture"; location.hash = "#login";
      });
      return;
    }
    saving = true; btn.setAttribute("aria-disabled", "true"); btn.textContent = "儲存中…";
    SL.api.saveRecord(a.id).then(function (res) {
      S.savedId = a.id; S.savedRecordId = res.record && res.record.id; S.records = null; S.pick = [];
      btn.textContent = "已儲存 · 查看我的紀錄";
      ui.toast(res.persisted ? "已存到我的紀錄" : "已加入紀錄，但這個瀏覽器無法長期保存");
    }, function (err) {
      btn.textContent = "儲存到我的紀錄";
      ui.toast(err.message || "沒有儲存成功，請再試一次");
    }).then(function () { saving = false; btn.removeAttribute("aria-disabled"); });
  });

  SL.views.report = { enter: enter };
})();
