// 首頁流動色塊背景：iOS 13 桌布輪廓，30fps；減少動態效果時靜止，捲出畫面或切到背景分頁時暫停
(function () {
  const cv = document.querySelector(".sl-backdrop");
  if (!cv) return;
  const ctx = cv.getContext("2d"), host = cv.parentElement;
  const sh = document.createElement("canvas"), shx = sh.getContext("2d"), SQ = 4, FAR = 4000;
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let w = 0, h = 0, dpr = 1, clock = 8, last = 0, acc = 0, visible = true, raf = 0;
  const BLOBS = [
    { c: ["#63e6e2", "#30b0c7"], g: [.10, .05, .30, .32], s: 1.1, p: [[-.08,-.08],[.42,-.08],[.41,.46],[.34,.36],[.24,.295],[.10,.265],[-.08,.22]] },
    { c: ["#64d2ff", "#2f7bff"], g: [.55, .80, .55, .45], s: 2.3, p: [[.30,-.08],[1.08,-.08],[1.08,.72],[.88,.79],[.70,.765],[.56,.71],[.45,.58],[.37,.43],[.30,.25],[.28,.08]] },
    { c: ["#1450f0", "#0a2a9a"], g: [.40, .55, .75, .20], s: 3.7, p: [[.29,-.08],[1.08,-.08],[1.08,.54],[.86,.58],[.67,.60],[.50,.545],[.39,.45],[.33,.30],[.28,.14]] },
    { c: ["#0b2468", "#060f33"], g: [.50, .30, .90, .05], s: 4.2, p: [[.42,-.08],[1.08,-.08],[1.08,.38],[.92,.46],[.78,.465],[.68,.36],[.60,.23],[.48,.16],[.43,.05]] },
    { c: ["#63e6be", "#00c7be"], g: [.00, .52, .14, .70], s: 5.0, p: [[-.08,.50],[.07,.52],[.145,.61],[.09,.70],[-.08,.75]] },
    { c: ["#5ac8fa", "#0a3ad6"], g: [.16, .32, .02, .62], s: 5.9, p: [[-.08,.29],[.08,.31],[.15,.40],[.155,.53],[.10,.65],[.02,.77],[-.08,.83]] },
    { c: ["#63e6be", "#00a896"], g: [.60, .70, .55, 1.0], s: 6.4, p: [[.36,.74],[.48,.68],[.60,.73],[.68,.82],[.76,.93],[.80,1.08],[.33,1.08],[.33,.86]] },
    { c: ["#4cb8ee", "#0a2fd0"], g: [.25, .72, .45, 1.0], s: 7.8, p: [[.19,1.08],[.20,.84],[.26,.72],[.38,.70],[.50,.75],[.58,.85],[.63,.95],[.64,1.08]] }
  ];

  function pts(b, t) {
    const dx = .015 * Math.sin(t * .11 + b.s), dy = .015 * Math.cos(t * .085 + b.s * 1.3);
    return b.p.map((q, i) => {
      const k = b.s * 3 + i * .7;
      return [(q[0] + dx + .016 * Math.sin(t * .24 + k) + .005 * Math.sin(t * .4 + k * 1.6)) * w,
              (q[1] + dy + .016 * Math.cos(t * .2 + k * 1.1) + .005 * Math.cos(t * .35 + k * 1.4)) * h];
    }).map((p, i, a) => {
      const n = a.length, l = a[(i - 1 + n) % n], r = a[(i + 1) % n];
      return [p[0] * .8 + (l[0] + r[0]) * .1, p[1] * .8 + (l[1] + r[1]) * .1];
    });
  }
  function path(q, c) {
    const n = q.length;
    c.beginPath(); c.moveTo(q[0][0], q[0][1]);
    for (let i = 0; i < n; i++) {
      const p0 = q[(i - 1 + n) % n], p1 = q[i], p2 = q[(i + 1) % n], p3 = q[(i + 2) % n];
      c.bezierCurveTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6, p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]);
    }
    c.closePath();
  }
  function shadowOf(q, color) {
    shx.setTransform(1 / SQ, 0, 0, 1 / SQ, 0, 0);
    shx.clearRect(0, 0, sh.width * SQ, sh.height * SQ);
    shx.save(); shx.translate(-FAR, 0);
    shx.shadowColor = color; shx.shadowBlur = 36 / dpr / SQ; shx.shadowOffsetX = FAR / SQ; shx.shadowOffsetY = 8 / dpr / SQ;
    path(q, shx); shx.fillStyle = "#000"; shx.fill(); shx.restore();
    let x0 = w, y0 = h, x1 = 0, y1 = 0;
    q.forEach(p => { x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); });
    x0 = Math.max(0, Math.floor((x0 - 48) / SQ)); y0 = Math.max(0, Math.floor((y0 - 48) / SQ));
    x1 = Math.min(sh.width, Math.ceil((x1 + 48) / SQ)); y1 = Math.min(sh.height, Math.ceil((y1 + 48) / SQ));
    if (x1 > x0 && y1 > y0) ctx.drawImage(sh, x0, y0, x1 - x0, y1 - y0, x0 * SQ, y0 * SQ, (x1 - x0) * SQ, (y1 - y0) * SQ);
  }
  function draw(t) {
    const dk = document.documentElement.getAttribute("data-bs-theme") === "dark" || (!document.documentElement.hasAttribute("data-bs-theme") && dark.matches);
    const alpha = dk ? .9 : .88, shadow = dk ? "rgba(0,0,0,.55)" : "rgba(10,35,95,.2)";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    BLOBS.forEach(b => {
      const q = pts(b, t), g = ctx.createLinearGradient(b.g[0] * w, b.g[1] * h, b.g[2] * w, b.g[3] * h);
      g.addColorStop(0, b.c[0]); g.addColorStop(1, b.c[1]);
      ctx.save(); ctx.globalAlpha = alpha; shadowOf(q, shadow); path(q, ctx); ctx.fillStyle = g; ctx.fill(); ctx.restore();
      ctx.save(); path(q, ctx); ctx.clip(); ctx.globalAlpha = .22; ctx.lineWidth = 6; ctx.strokeStyle = "rgba(255,255,255,.6)"; ctx.stroke(); ctx.restore();
    });
  }
  function resize() {
    dpr = Math.min(devicePixelRatio || 1, 1.5);
    w = host.clientWidth; h = host.clientHeight;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    sh.width = Math.ceil(w / SQ); sh.height = Math.ceil(h / SQ);
    draw(clock);
  }
  function loop(ts) {
    raf = 0;
    if (still || !visible || document.hidden) return;
    const dt = last ? Math.min(.1, (ts - last) / 1000) : 0; last = ts; acc += dt; clock += dt;
    if (acc >= 1 / 30) { acc = 0; draw(clock); }
    raf = requestAnimationFrame(loop);
  }
  function play() { if (!raf && !still) { last = 0; raf = requestAnimationFrame(loop); } }
  new ResizeObserver(resize).observe(host);
  new IntersectionObserver(es => { visible = es[0].isIntersecting; if (visible) play(); }).observe(host);
  document.addEventListener("visibilitychange", play);
  new MutationObserver(() => draw(clock)).observe(document.documentElement, { attributes: true, attributeFilter: ["data-bs-theme"] });
  resize(); play();
})();
