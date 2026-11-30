window.SL = window.SL || {};

SL.apiMock = function () {
  var P = SL.config.storagePrefix, STORE = P + "records.v2", HIDE = P + "hidden.v1", LEGACY = P + "records.v1";
  var KEYS = SL.contract.KEYS;
  var SPAN = [[30, 70], [15, 45], [12, 40], [70, 96], [4, 26], [38, 76]], BASE = [52, 28, 22, 88, 9, 62];
  var MAP = { spots: [[36, 32], [58, 24], [70, 44], [40, 58], [66, 62], [52, 72]], redAreas: [[28, 54], [74, 52], [50, 40]], pores: [[50, 54], [45, 60], [55, 60], [36, 50], [64, 50]] };
  var SEED = [
    { id: "s4", takenAt: "2026-11-29T21:30:00+08:00", source: "camera", note: "前鏡頭 · 自然光", unevenLight: false, v: [52, 28, 22, 88, 9, 62] },
    { id: "s3", takenAt: "2026-11-15T09:12:00+08:00", source: "camera", note: "前鏡頭 · 自然光", unevenLight: false, v: [55, 30, 24, 86, 10, 58] },
    { id: "s2", takenAt: "2026-11-01T22:05:00+08:00", source: "camera", note: "前鏡頭 · 檯燈 · 光源不同", unevenLight: false, v: [58, 29, 23, 84, 11, 53] },
    { id: "s1", takenAt: "2026-10-18T08:40:00+08:00", source: "camera", note: "前鏡頭 · 自然光", unevenLight: false, v: [60, 31, 25, 85, 12, 55] }
  ];
  var analyses = {};

  function wait(v, ms) { return new Promise(function (r) { setTimeout(function () { r(v); }, ms || 250); }); }
  function read(k, d) { try { var v = JSON.parse(localStorage.getItem(k) || "null"); return v == null ? d : v; } catch (e) { return d; } }
  function write(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function lvOf(x) { return x < 15 ? 0 : x < 35 ? 1 : x < 55 ? 2 : x < 75 ? 3 : 4; }
  function overallOf(v) { return Math.round(100 - v.reduce(function (a, b) { return a + b; }, 0) / v.length * .83); }
  function clampV(i, x) { return Math.round(Math.max(SPAN[i][0], Math.min(SPAN[i][1], x))); }
  function rnd(seed) { seed = seed >>> 0 || 1; return function () { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }; }
  function toScores(v) { var o = {}; KEYS.forEach(function (k, i) { o[k] = v[i]; }); return o; }

  function seedRecord(r) { return { id: r.id, takenAt: r.takenAt, source: r.source, note: r.note, unevenLight: r.unevenLight, overall: overallOf(r.v), scores: toScores(r.v) }; }

  function migrate() {
    var old = read(LEGACY, null);
    if (!Array.isArray(old)) return;
    var y = new Date().getFullYear(), mine = read(STORE, []);
    old.forEach(function (r) {
      if (!r || !Array.isArray(r.v) || typeof r.d !== "string") return;
      var md = r.d.split("/"), hm = (r.t || "0:0").split(":"), pad = function (n) { return ("0" + (parseInt(n, 10) || 0)).slice(-2); };
      var t = new Date(y + "-" + pad(md[0]) + "-" + pad(md[1]) + "T" + pad(hm[0]) + ":" + pad(hm[1]) + ":00");
      if (isNaN(t)) return;
      mine.push({ id: r.id, takenAt: t.toISOString(), source: /相簿/.test(r.m) ? "photo" : "camera", note: r.m || "", unevenLight: /光線不均/.test(r.m || ""), overall: r.s, scores: toScores(r.v) });
    });
    write(STORE, mine);
    try { localStorage.removeItem(LEGACY); } catch (e) {}
  }
  migrate();

  function build(v, source, light) {
    var id = "a" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), ind = {};
    KEYS.forEach(function (k, i) { ind[k] = { score: v[i], level: lvOf(v[i]) }; });
    var n = { spots: Math.max(1, Math.min(6, Math.round(v[0] / 9))), redAreas: Math.max(1, Math.min(3, Math.round(v[5] / 20))), pores: Math.max(1, Math.min(5, Math.round(v[3] / 18))) };
    var raw = {
      id: id, takenAt: new Date().toISOString(), source: source, demo: true, overall: overallOf(v), indicators: ind, lighting: light,
      regions: { spots: MAP.spots.slice(0, n.spots), redAreas: MAP.redAreas.slice(0, n.redAreas), pores: MAP.pores.slice(0, n.pores) }
    };
    analyses[id] = raw;
    return raw;
  }
  function fromCamera(source) {
    var r = rnd(Date.now());
    var v = BASE.map(function (b, i) { return clampV(i, b + (r() - .5) * 18); });
    return build(v, source, { uneven: r() < .4, brighterSide: r() < .5 ? "left" : "right", stops: +(.6 + r() * 1.2).toFixed(1) });
  }
  function fromPhoto(file, source) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file), img = new Image();
      function done(raw) { URL.revokeObjectURL(url); resolve(raw); }
      img.onload = function () {
        try {
          var N = 64, c = document.createElement("canvas"); c.width = N; c.height = N;
          var x = c.getContext("2d"); x.drawImage(img, 0, 0, N, N);
          var d = x.getImageData(0, 0, N, N).data, M = N * N, lum = new Float32Array(M), sum = 0, sum2 = 0, red = 0, ls = 0, rs = 0, ln = 0, rn = 0, edge = 0, i, col;
          for (i = 0; i < M; i++) {
            var R = d[i * 4], G = d[i * 4 + 1], B = d[i * 4 + 2], Y = .2126 * R + .7152 * G + .0722 * B;
            lum[i] = Y; sum += Y; sum2 += Y * Y; red += Math.max(0, R - G); col = i % N;
            if (col < N / 3) { ls += Y; ln++; } else if (col >= 2 * N / 3) { rs += Y; rn++; }
          }
          for (var yy = 1; yy < N - 1; yy++) for (var xx = 1; xx < N - 1; xx++) { var k = yy * N + xx; edge += Math.abs(lum[k] - lum[k + 1]) + Math.abs(lum[k] - lum[k + N]); }
          var mean = sum / M, sd = Math.sqrt(Math.max(0, sum2 / M - mean * mean)), lm = ls / ln, rm = rs / rn, stops = Math.abs(Math.log((lm + 1) / (rm + 1)) / Math.LN2);
          edge /= (N - 2) * (N - 2) * 2; red /= M;
          var r = rnd(Math.round(sum + red * 7 + edge * 13)), j = function () { return (r() - .5) * 8; };
          done(build([clampV(0, 40 + sd * .35 + j()), clampV(1, 20 + edge * .6 + j()), clampV(2, 15 + edge * .9 + j()), clampV(3, 75 + edge * .5 + j()), clampV(4, 6 + (255 - mean) * .08 + j()), clampV(5, 40 + red * .9 + j())],
            source || "photo", { uneven: stops > .35, brighterSide: lm > rm ? "left" : "right", stops: +Math.max(.4, stops * 2).toFixed(1) }));
        } catch (e) { done(fromCamera(source || "photo")); }
      };
      img.onerror = function () { done(fromCamera(source || "photo")); };
      img.src = url;
    });
  }

  function hidden() { var h = read(HIDE, []); return Array.isArray(h) ? h : []; }
  function all() {
    var h = hidden(), mine = read(STORE, []);
    return (Array.isArray(mine) ? mine : []).concat(SEED.filter(function (r) { return h.indexOf(r.id) < 0; }).map(seedRecord));
  }

  return {
    capabilities: { demo: true, resetDemo: true, sample: true },

    sample: function () {
      return { id: "sample", takenAt: "2026-11-29T21:30:00+08:00", source: "camera", demo: true, overall: overallOf(BASE),
        indicators: toScoresLv(BASE), lighting: { uneven: true, brighterSide: "left", stops: 1.4 }, regions: { spots: MAP.spots, redAreas: MAP.redAreas, pores: MAP.pores } };
    },

    analyze: function (input) {
      return (input.file ? fromPhoto(input.file, input.source) : Promise.resolve(fromCamera("camera"))).then(function (raw) { return wait(raw, 400); });
    },

    listRecords: function () { return wait(all()); },

    saveRecord: function (analysisId) {
      var a = analyses[analysisId];
      if (!a) return Promise.reject(new Error("找不到這次的分析結果，請重新分析"));
      var scores = {}; KEYS.forEach(function (k) { scores[k] = a.indicators[k].score; });
      var rec = { id: "u" + Date.now(), takenAt: a.takenAt, source: a.source, note: (a.source === "photo" ? "相簿照片" : "前鏡頭 · 自然光") + (a.lighting.uneven ? " · 光線不均" : ""), unevenLight: a.lighting.uneven, overall: a.overall, scores: scores };
      var mine = read(STORE, []); mine.unshift(rec);
      var persisted = write(STORE, mine);
      return wait({ record: rec, persisted: persisted });
    },

    deleteRecord: function (id) {
      if (/^s\d$/.test(id)) { var h = hidden(); if (h.indexOf(id) < 0) h.push(id); write(HIDE, h); }
      else write(STORE, read(STORE, []).filter(function (r) { return r.id !== id; }));
      return wait(null);
    },

    resetDemo: function () {
      try { localStorage.removeItem(STORE); localStorage.removeItem(HIDE); } catch (e) {}
      return wait(null);
    },

    sendContact: function () { return wait({ delivered: false }); }
  };

  function toScoresLv(v) { var o = {}; KEYS.forEach(function (k, i) { o[k] = { score: v[i], level: lvOf(v[i]) }; }); return o; }
};
