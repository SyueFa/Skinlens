/* 我的紀錄：趨勢圖 (Chart.js) + 列表 + 任兩筆前後比較 */
$(function () {
  const NAMES = {overall: "綜合分數", spots: "斑點", wrinkles: "皺紋", texture: "紋理", pores: "毛孔",
                 brown_spots: "棕色斑", red_areas: "紅色區", uv_spots: "紫外線色斑", porphyrins: "紫質"};
  let rows = [], chart = null;
  const NOTES = {
    abs: "量測值是有單位的實際量 (面積 %、皺紋長度 mm、每平方公分毛孔數…)，越低越好。VISIA 的驗證研究發現重拍時量測值只差約 3%，百分位約差 9%，所以追蹤變化建議看量測值。",
    score: "0–100 分是和參考族群比較換算的 (越高越好)；評分方式更新時，舊紀錄的分數可能跟著不同，追蹤變化建議看量測值。"};
  const selected = new Set();

  SL.api("GET", "/api/history").then(data => {
    rows = data;
    if (!rows.length) { $("#empty").removeClass("d-none"); return; }
    $("#has-data").removeClass("d-none");
    fillMetrics();
    drawChart($("#metric").val());
    drawList();
  }).catch(err => SL.toast(err.message, "danger"));

  $("#metric").on("change", function () { drawChart(this.value); });
  $("#mode").on("change", function () { fillMetrics(); drawChart($("#metric").val()); drawCompare(); });

  const mode = () => $("#mode").val();
  function metricKeys() {
    const all = Object.keys(rows[0].scores);
    if (mode() === "score") return ["overall", ...all];
    return all.filter(k => rows.some(r => r.absolute && r.absolute[k]));      // 有量測值的指標
  }
  function fillMetrics() {
    const prev = $("#metric").val();
    const keys = metricKeys();
    $("#metric").html(keys.map(k => `<option value="${k}">${NAMES[k] || k}</option>`).join(""));
    if (keys.includes(prev)) $("#metric").val(prev);
    $("#mode-note").text(NOTES[mode()]);
  }
  function value(r, k) { return k === "overall" ? r.overall_score : r.scores[k]; }
  function absOf(r, k) { return (r.absolute && r.absolute[k]) || null; }
  function absUnit(k) { const a = rows.map(r => absOf(r, k)).find(Boolean); return a ? a : null; }

  function drawChart(k) {
    const pts = [...rows].reverse();
    const css = getComputedStyle(document.documentElement);
    const color = css.getPropertyValue("--sl-primary").trim() || "#22707a";
    if (chart) chart.destroy();
    if (!k) return;
    const abs = mode() === "abs", u = abs ? absUnit(k) : null;
    chart = new Chart(document.getElementById("trend"), {
      type: "line",
      data: {labels: pts.map(r => SL.fmtDate(r.created_at)),
             datasets: [{label: NAMES[k] || k, data: pts.map(r => abs ? (absOf(r, k)?.value ?? null) : value(r, k)),
                         borderColor: color, backgroundColor: color + "22", fill: true, tension: .3, pointRadius: 4,
                         spanGaps: true}]},
      options: {maintainAspectRatio: false, plugins: {legend: {display: false}},
                scales: {y: abs ? {beginAtZero: true, title: {display: true, text: u ? `${u.name} (${u.unit}，越低越好)` : ""}}
                                : {min: 0, max: 100, title: {display: true, text: "分數 (越高越好)"}}}}
    });
  }

  function drawList() {
    $("#list").html(rows.map(r => `
      <div class="sl-hist-item d-flex gap-3 align-items-center" data-id="${r.id}">
        <input class="form-check-input flex-none" type="checkbox" value="${r.id}" aria-label="選擇這筆比較" ${selected.has(r.id) ? "checked" : ""}>
        <div class="flex-grow-1" style="min-width:0">
          <div class="small text-body-secondary">${SL.fmtDate(r.created_at)} · ${SL.LIGHTING[r.lighting] || r.lighting}</div>
          <div class="text-truncate">${SL.esc(r.summary)}</div>
        </div>
        <div class="text-end"><div class="fs-5 fw-bold tabular">${Math.round(r.overall_score)}</div></div>
        <div class="d-flex gap-1">
          <a class="btn btn-sm btn-outline-primary" href="/history/${r.id}">報告</a>
          <button class="btn btn-sm btn-outline-danger btn-del" aria-label="刪除"><i class="bi bi-trash"></i></button>
        </div>
      </div>`).join(""));
  }

  $("#list").on("change", "input[type=checkbox]", function () {
    if (this.checked) {
      if (selected.size >= 2) { const first = selected.values().next().value; selected.delete(first);
        $(`#list input[value="${first}"]`).prop("checked", false); }
      selected.add(this.value);
    } else selected.delete(this.value);
    drawCompare();
  });

  // 刪除：第一次點變成「確定？」，再點一次才刪
  $("#list").on("click", ".btn-del", function () {
    const $b = $(this), id = $b.closest("[data-id]").data("id");
    if (!$b.hasClass("confirming")) {
      $b.addClass("confirming btn-danger text-white").removeClass("btn-outline-danger").html("確定？");
      setTimeout(() => $b.removeClass("confirming btn-danger text-white").addClass("btn-outline-danger").html('<i class="bi bi-trash"></i>'), 3000);
      return;
    }
    SL.api("DELETE", `/api/history/${id}`).then(() => {
      rows = rows.filter(r => r.id !== id); selected.delete(id);
      SL.toast("已刪除");
      if (!rows.length) { $("#has-data").addClass("d-none"); $("#empty").removeClass("d-none"); return; }
      drawList(); drawChart($("#metric").val()); drawCompare();
    }).catch(err => SL.toast(err.message, "danger"));
  });

  function drawCompare() {
    if (selected.size < 2) { $("#compare-hint").removeClass("d-none"); $("#compare-body").empty(); return; }
    $("#compare-hint").addClass("d-none");
    const [a, b] = [...selected].map(id => rows.find(r => r.id === id))
                                .sort((x, y) => new Date(x.created_at) - new Date(y.created_at));
    if (mode() === "abs") return drawCompareAbs(a, b);
    const keys = ["overall", ...Object.keys(a.scores)];
    const line = k => {
      const d = Math.round(value(b, k) - value(a, k));
      const cls = d > 0 ? "sl-delta-up" : d < 0 ? "sl-delta-down" : "text-body-secondary";
      const icon = d > 0 ? "bi-arrow-up" : d < 0 ? "bi-arrow-down" : "bi-dash";
      return `<tr><td>${NAMES[k] || k}</td><td class="tabular text-end">${Math.round(value(a, k))}</td>
              <td class="tabular text-end">${Math.round(value(b, k))}</td>
              <td class="tabular text-end ${cls}"><i class="bi ${icon}"></i> ${Math.abs(d)}</td></tr>`;
    };
    const better = keys.filter(k => k !== "overall" && value(b, k) - value(a, k) >= 3).map(k => NAMES[k]);
    $("#compare-body").html(`
      <div class="small text-body-secondary mb-2">${SL.fmtDate(a.created_at)} → ${SL.fmtDate(b.created_at)}</div>
      <table class="table table-sm align-middle mb-2"><thead><tr><th>指標</th><th class="text-end">之前</th><th class="text-end">之後</th><th class="text-end">變化</th></tr></thead>
      <tbody>${keys.map(line).join("")}</tbody></table>
      <p class="small mb-0">${better.length ? `<i class="bi bi-emoji-smile text-success"></i> 進步：${better.join("、")}` : "各項指標變化不大；保養通常要 8~12 週才看得出差異。"}</p>
      ${deviceWarn(a, b)}
      <p class="small text-body-secondary mb-0 mt-1">拍攝光線、手機不同都會影響分數，比較時請用同一支手機、在同樣環境拍。</p>`);
  }

  function deviceWarn(a, b) {
    return a.device && b.device && a.device !== b.device
      ? `<div class="alert alert-warning py-2 px-3 small mt-2 mb-0"><i class="bi bi-exclamation-triangle"></i>
           兩次用不同裝置拍攝 (${SL.esc(a.device)} → ${SL.esc(b.device)})。不同手機的調色風格不同，分數差異可能不是膚況改變；追蹤變化請固定用同一支手機。</div>`
      : "";
  }

  // 量測值比較：變化 % (越低越好)。重拍誤差還沒用手機實測，先用 10% 當「明顯變化」(VISIA 約 3%)
  const CHANGE_PCT = 10;
  function drawCompareAbs(a, b) {
    const keys = Object.keys(a.scores).filter(k => absOf(a, k) && absOf(b, k));
    const fmt = v => (+v.toFixed(Math.abs(v) >= 10 ? 1 : 2)).toLocaleString();
    const pct = k => { const x = absOf(a, k).value, y = absOf(b, k).value;
                       return x > 0 ? 100 * (y - x) / x : (y > 0 ? Infinity : 0); };
    const line = k => {
      const p = pct(k), big = Math.abs(p) >= CHANGE_PCT;
      const cls = !big ? "text-body-secondary" : p < 0 ? "sl-delta-up" : "sl-delta-down";
      const icon = p < 0 ? "bi-arrow-down" : p > 0 ? "bi-arrow-up" : "bi-dash";
      const txt = isFinite(p) ? `${Math.abs(Math.round(p))}%` : "新出現";
      return `<tr><td>${NAMES[k] || k}<div class="small text-body-secondary">${SL.esc(absOf(a, k).name)} (${SL.esc(absOf(a, k).unit)})</div></td>
              <td class="tabular text-end">${fmt(absOf(a, k).value)}</td><td class="tabular text-end">${fmt(absOf(b, k).value)}</td>
              <td class="tabular text-end ${cls}"><i class="bi ${icon}"></i> ${txt}</td></tr>`;
    };
    const better = keys.filter(k => pct(k) <= -CHANGE_PCT).map(k => NAMES[k]);
    $("#compare-body").html(`
      <div class="small text-body-secondary mb-2">${SL.fmtDate(a.created_at)} → ${SL.fmtDate(b.created_at)}</div>
      ${keys.length ? `<table class="table table-sm align-middle mb-2"><thead><tr><th>量測值 (越低越好)</th><th class="text-end">之前</th><th class="text-end">之後</th><th class="text-end">變化</th></tr></thead>
      <tbody>${keys.map(line).join("")}</tbody></table>` : `<p class="small">這兩筆沒有共同的量測值。</p>`}
      <p class="small mb-0">${better.length ? `<i class="bi bi-emoji-smile text-success"></i> 減少 ${CHANGE_PCT}% 以上：${better.join("、")}` : "各項量測值變化都不到 " + CHANGE_PCT + "%；保養通常要 8~12 週才看得出差異。"}</p>
      ${deviceWarn(a, b)}
      <p class="small text-body-secondary mb-0 mt-1">變化 ${CHANGE_PCT}% 以內可能只是重拍的誤差。請用同一支手機、在同樣環境拍再比較。</p>`);
  }
});
