/* 逐顆病灶標註 (/admin/lesions)：候選點點一下 是 → 不是 → 是…；空白處點一下補漏掉的病灶 */
$(function () {
  const IND = {spots: "斑點", brown_spots: "棕色斑", pores: "毛孔"};
  const COLOR = {null: "#f5c518", yes: "#2ecc71", no: "#ff4d4f", added: "#3da5ff"};
  let items = [], skip = 0, idx = -1, cur = null, zoom = 2, dirty = false, done = new Set();
  const $stage = $("#ls-stage");

  const ind = () => $("#ls-ind").val();
  const key = (id, k) => `${id}|${k}`;

  // ---------------- 照片清單
  SL.api("GET", "/api/admin/stats").then(s => {
    Object.keys(s.sources).sort().forEach(src => $("#ls-source").append(`<option value="${SL.esc(src)}">${SL.esc(src)}</option>`));
  });

  function loadDone() {
    return SL.api("GET", "/api/admin/lesions").then(rows => { done = new Set(rows.map(r => key(r.image_id, r.indicator))); });
  }

  function paintList() {
    $("#ls-list .list-group-item").each(function () {
      $(this).find(".badge").toggleClass("d-none", !done.has(key($(this).data("id"), ind())));
    });
  }

  function loadList(reset) {
    if (reset) { skip = 0; items = []; $("#ls-list").empty(); }
    const src = $("#ls-source").val();
    return SL.api("GET", `/api/admin/images?limit=50&skip=${skip}${src ? "&source=" + encodeURIComponent(src) : ""}`).then(r => {
      const start = items.length;
      items = items.concat(r.items); skip += r.items.length;
      $("#ls-total").text(`共 ${r.total.toLocaleString()} 張`);
      $("#ls-list").append(r.items.map((it, i) => `
        <button class="list-group-item list-group-item-action d-flex justify-content-between" data-id="${it.id}" data-i="${start + i}">
          <span>${SL.esc(it.source || "upload")} · ${it.id.slice(-6)}</span>
          <span class="badge rounded-pill text-bg-success text-nowrap align-self-center flex-shrink-0 d-none">已標</span>
        </button>`).join(""));
      $("#ls-more").toggle(skip < r.total);
      paintList();
    }).catch(err => SL.toast(err.message, "danger"));
  }

  // ---------------- 標註畫面
  function counts() {
    if (!cur) return {};
    const c = {yes: 0, no: 0, null: 0};
    cur.candidates.forEach(p => c[p.label ?? null]++);
    return {...c, added: cur.added.length};
  }

  function renderCounts() {
    const c = counts();
    if (!cur) { $("#ls-counts").text("—"); return; }
    const prec = c.yes + c.no ? Math.round(100 * c.yes / (c.yes + c.no)) + "%" : "—";
    const rec = c.yes + c.added ? Math.round(100 * c.yes / (c.yes + c.added)) + "%" : "—";
    $("#ls-counts").html(`
      <div>${IND[cur.indicator]} · 候選 ${cur.candidates.length} 個</div>
      <div><span style="color:${COLOR.yes}">●</span> 是 ${c.yes}　<span style="color:${COLOR.no}">●</span> 不是 ${c.no}
           <span style="color:${COLOR.null}">●</span> 還沒看 ${c.null}　<span style="color:${COLOR.added}">●</span> 補的 ${c.added}</div>
      <div class="mt-1">這版演算法在這張：正確率 ${prec}、找到率 ${rec}</div>
      ${cur.saved ? `<div class="mt-1 text-success"><i class="bi bi-check2"></i> 已儲存${dirty ? " (有未儲存的修改)" : ""}</div>` :
                    dirty ? `<div class="mt-1 text-warning">尚未儲存</div>` : ""}`);
    $("#ls-rest-yes, #ls-rest-no").prop("disabled", !c.null);
  }

  function draw() {
    const cv = document.getElementById("ls-canvas");
    if (!cv || !cur) return;
    const [w, h] = cur.size;
    cv.width = w * zoom; cv.height = h * zoom;
    $("#ls-img").css({width: w * zoom, height: h * zoom});
    const g = cv.getContext("2d");
    g.clearRect(0, 0, cv.width, cv.height);
    if (!$("#ls-marks").is(":checked")) return;
    g.lineWidth = 1.5;
    const ring = (p, color, cross) => {
      const r = Math.max(p.r * zoom + 2, 4);
      g.strokeStyle = color; g.beginPath(); g.arc(p.x * zoom, p.y * zoom, r, 0, 2 * Math.PI); g.stroke();
      if (cross) {
        g.beginPath(); g.moveTo(p.x * zoom - r * .7, p.y * zoom - r * .7); g.lineTo(p.x * zoom + r * .7, p.y * zoom + r * .7);
        g.moveTo(p.x * zoom + r * .7, p.y * zoom - r * .7); g.lineTo(p.x * zoom - r * .7, p.y * zoom + r * .7); g.stroke();
      }
    };
    cur.candidates.forEach(p => ring(p, COLOR[p.label ?? null], p.label === "no"));
    g.fillStyle = COLOR.added;
    cur.added.forEach(p => { g.beginPath(); g.arc(p.x * zoom, p.y * zoom, Math.max(p.r * zoom, 3), 0, 2 * Math.PI); g.fill(); });
  }

  function setDirty(v) { dirty = v; $("#ls-save, #ls-next").prop("disabled", !cur); renderCounts(); }

  function open(i) {
    if (dirty && !confirm("這張還沒儲存，確定要換一張嗎？")) return;
    const it = items[i];
    if (!it) return;
    idx = i;
    $("#ls-list .list-group-item").removeClass("active").filter(`[data-i="${i}"]`).addClass("active");
    $stage.html(`<div class="d-flex align-items-center gap-2 m-3 small text-body-secondary"><span class="spinner-border spinner-border-sm"></span> 偵測中…</div>`);
    $("#ls-status").text("");
    SL.api("GET", `/api/admin/lesions/${it.id}?indicator=${ind()}`).then(r => {
      cur = {...r, image_id: it.id};
      cur.candidates.forEach(p => { p.label = p.label ?? null; });
      $stage.html(`<div class="sl-lesion-wrap"><img id="ls-img" src="${r.image}" alt="前處理後的臉部影像"><canvas id="ls-canvas"></canvas></div>`);
      $("#ls-img").on("load", draw);
      setDirty(false);
      $("#ls-status").text(`照片 ${it.id.slice(-6)} · 臉部座標 ${r.size[0]}×${r.size[1]} · ${r.saved ? "載入已存的標註" : "新的標註"}`);
    }).catch(err => { cur = null; $stage.html(`<p class="text-danger small m-3">${SL.esc(err.message)}</p>`); setDirty(false); });
  }

  // 點擊：先找候選點 / 補的點，都沒有就新增一個補的點
  $stage.on("click", "#ls-canvas", function (e) {
    if (!cur) return;
    const x = e.offsetX / zoom, y = e.offsetY / zoom;
    const near = (p, tol) => Math.hypot(p.x - x, p.y - y) <= tol;
    const ai = cur.added.findIndex(p => near(p, Math.max(p.r, 3) + 2 / zoom));
    if (ai >= 0) { cur.added.splice(ai, 1); }
    else {
      const hits = cur.candidates.filter(p => near(p, Math.max(p.r * 1.5, 4)));
      if (hits.length) {
        const p = hits.reduce((a, b) => Math.hypot(a.x - x, a.y - y) <= Math.hypot(b.x - x, b.y - y) ? a : b);
        p.label = p.label === "yes" ? "no" : "yes";
      } else {
        const rs = cur.candidates.map(p => p.r).sort((a, b) => a - b);
        cur.added.push({x: +x.toFixed(1), y: +y.toFixed(1), r: rs.length ? rs[rs.length >> 1] : 3});
      }
    }
    setDirty(true); draw();
  });

  function restAs(label) {
    cur.candidates.forEach(p => { if (p.label === null) p.label = label; });
    setDirty(true); draw();
  }
  $("#ls-rest-yes").on("click", () => restAs("yes"));
  $("#ls-rest-no").on("click", () => restAs("no"));

  function save() {
    if (!cur) return Promise.reject(new Error("沒有標註"));
    return SL.api("POST", "/api/admin/lesions", {image_id: cur.image_id, indicator: cur.indicator, size: cur.size,
                                                 candidates: cur.candidates, added: cur.added}).then(r => {
      cur.saved = true; done.add(key(cur.image_id, cur.indicator)); paintList(); setDirty(false);
      SL.toast("已儲存", "success");
      return r;
    });
  }
  $("#ls-save").on("click", () => save().catch(err => SL.toast(err.message, "danger")));
  $("#ls-next").on("click", () => save().then(() => {
    if (idx + 1 < items.length) open(idx + 1);
    else if ($("#ls-more").is(":visible")) loadList(false).then(() => open(idx + 1));
    else SL.toast("已經是最後一張", "info");
  }).catch(err => SL.toast(err.message, "danger")));

  // ---------------- 其他控制
  $("#ls-zoom").on("click", "button", function () {
    zoom = +$(this).data("z");
    $("#ls-zoom button").removeClass("active"); $(this).addClass("active");
    draw();
  });
  $("#ls-marks").on("change", draw);
  $("#ls-list").on("click", ".list-group-item", function () { open(+$(this).data("i")); });
  $("#ls-more").on("click", () => loadList(false));
  $("#ls-source").on("change", () => loadList(true));
  $("#ls-ind").on("change", () => { paintList(); if (idx >= 0) open(idx); });
  window.addEventListener("beforeunload", e => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  $("#ls-eval").on("click", function () {
    const $b = $(this).prop("disabled", true);
    $("#ls-eval-out").html(`<span class="spinner-border spinner-border-sm"></span> 評估中…`);
    SL.api("GET", "/api/admin/lesions/eval").then(r => {
      const rows = Object.values(r);
      const pct = v => v == null ? "—" : Math.round(100 * v) + "%";
      $("#ls-eval-out").html(rows.length ? `<table class="table table-sm align-middle mb-0">
        <thead><tr><th>指標</th><th>照片</th><th>找到率</th><th>正確率</th><th>F1</th></tr></thead>
        <tbody>${rows.map(o => `<tr><td>${SL.esc(o.name)}</td><td class="tabular">${o.images}${o.skipped ? ` <span class="text-body-secondary">(略過 ${o.skipped})</span>` : ""}</td>
          <td class="tabular">${pct(o.recall)}</td><td class="tabular">${pct(o.precision)}</td><td class="tabular">${pct(o.f1)}</td></tr>`).join("")}</tbody></table>
        <div class="text-body-secondary mt-1">答案 ${rows.map(o => `${o.name} ${o.truth} 個`).join("、")}</div>` : "還沒有任何標註");
    }).catch(err => $("#ls-eval-out").html(`<span class="text-danger">${SL.esc(err.message)}</span>`))
      .always(() => $b.prop("disabled", false));
  });

  loadDone().then(() => loadList(true));
});
