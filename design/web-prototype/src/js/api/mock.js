window.SL = window.SL || {};

SL.apiMock = function () {
  var P = SL.config.storagePrefix, STORE = P + "records.v3", HIDE = P + "hidden.v1", LEGACY = P + "records.v1", SEV = P + "records.v2";
  var KEYS = SL.contract.KEYS;
  var SPAN = [[30, 70], [15, 45], [12, 40], [70, 96], [4, 26], [38, 76]], BASE = [52, 28, 22, 88, 9, 62];
  var MAP = { spots: [[36, 32], [58, 24], [70, 44], [40, 58], [66, 62], [52, 72]], wrinkles: [[30, 40], [70, 40], [50, 22], [38, 70], [62, 70]], texture: [[30, 58], [70, 58], [34, 64], [66, 64]],
    pores: [[50, 54], [45, 60], [55, 60], [36, 50], [64, 50]], brownSpots: [[32, 48], [68, 46], [44, 28], [60, 30]], redAreas: [[28, 54], [74, 52], [50, 40]] };
  var ABS = [["斑點面積", "%", .08], ["皺紋總長度", "mm", 3], ["粗糙度", "%", .1], ["毛孔密度", "個/cm²", .6], ["色斑面積", "%", .12], ["紅色區面積", "%", .1]];
  var CNT = [["斑點", .2], ["皺紋", .3], null, ["毛孔", 4], ["色斑", .17], ["發炎紅點", .12]];
  function absOf(v) { var o = {}; KEYS.forEach(function (k, i) { o[k] = { name: ABS[i][0], value: Math.round(v[i] * ABS[i][2] * 10) / 10, unit: ABS[i][1] }; }); return o; }
  function ind(v) {
    var o = {}, a = absOf(v);
    KEYS.forEach(function (k, i) { o[k] = { score: 100 - v[i], level: lvOf(v[i]), count: CNT[i] ? Math.round(v[i] * CNT[i][1]) : null, countName: CNT[i] ? CNT[i][0] : "", absolute: a[k] }; });
    return o;
  }
  function regionsOf(v) { var o = {}; KEYS.forEach(function (k, i) { o[k] = MAP[k].slice(0, Math.max(1, Math.min(MAP[k].length, Math.round(v[i] / 15)))); }); return o; }
  var SEED = [
    { id: "s4", takenAt: "2026-11-29T21:30:00+08:00", source: "camera", note: "前鏡頭 · 自然光", unevenLight: false, v: [52, 28, 22, 88, 9, 62] },
    { id: "s3", takenAt: "2026-11-15T09:12:00+08:00", source: "camera", note: "前鏡頭 · 自然光", unevenLight: false, v: [55, 30, 24, 86, 10, 58] },
    { id: "s2", takenAt: "2026-11-01T22:05:00+08:00", source: "camera", note: "前鏡頭 · 檯燈 · 光源不同", unevenLight: false, v: [58, 29, 23, 84, 11, 53] },
    { id: "s1", takenAt: "2026-10-18T08:40:00+08:00", source: "camera", note: "前鏡頭 · 自然光", unevenLight: false, v: [60, 31, 25, 85, 12, 55] }
  ];
  var analyses = {};

  function wait(v, ms) { return new Promise(function (r) { setTimeout(function () { r(v); }, ms || 250); }); }
  var mem = {};
  function read(k, d) { if (k in mem) return mem[k]; try { var v = JSON.parse(localStorage.getItem(k) || "null"); return v == null ? d : v; } catch (e) { return d; } }
  function write(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); delete mem[k]; return true; } catch (e) { mem[k] = v; return false; } }
  function lvOf(x) { return x < 20 ? 0 : x < 40 ? 1 : x < 60 ? 2 : x < 80 ? 3 : 4; }
  function overallOf(v) { return Math.round(100 - v.reduce(function (a, b) { return a + b; }, 0) / v.length * .83); }
  function clampV(i, x) { return Math.round(Math.max(SPAN[i][0], Math.min(SPAN[i][1], x))); }
  function rnd(seed) { seed = seed >>> 0 || 1; return function () { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }; }
  // v 是「明顯程度」(越高越明顯，決定等級)；對外的分數和後端一樣是越高越好 = 100 − v
  function toScores(v) { var o = {}; KEYS.forEach(function (k, i) { o[k] = 100 - v[i]; }); return o; }

  function seedRecord(r) { return { id: r.id, takenAt: r.takenAt, source: r.source, note: r.note, unevenLight: r.unevenLight, overall: overallOf(r.v), scores: toScores(r.v), absolute: absOf(r.v) }; }

  function migrate() {
    var sev = read(SEV, null);
    if (Array.isArray(sev)) {
      write(STORE, read(STORE, []).concat(sev.filter(function (r) { return r && r.scores; }).map(function (r) {
        var s = {}; KEYS.forEach(function (k) { s[k] = typeof r.scores[k] === "number" ? 100 - r.scores[k] : r.scores[k]; });
        return Object.assign({}, r, { scores: s });
      })));
      try { localStorage.removeItem(SEV); } catch (e) {}
    }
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
    var id = "a" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    var raw = { id: id, takenAt: new Date().toISOString(), source: source, demo: true, overall: overallOf(v), indicators: ind(v), lighting: light, regions: regionsOf(v) };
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
  var allRecords = all;   // 帳號區塊裡的 all() 是帳號清單，刪除資料時要用這個

  return {
    capabilities: { demo: true, resetDemo: true, sample: true, contact: true, autoSave: false, accounts: true },

    sample: function () {
      return { id: "sample", takenAt: "2026-11-29T21:30:00+08:00", source: "camera", demo: true, overall: overallOf(BASE),
        indicators: ind(BASE), lighting: { uneven: true, brighterSide: "left", stops: 1.4 }, regions: MAP };
    },

    analyze: function (input) {
      return (input.file ? fromPhoto(input.file, input.source) : Promise.resolve(fromCamera("camera"))).then(function (raw) { return wait(raw, 400); });
    },

    listRecords: function () { return wait(all()); },

    saveRecord: function (analysisId) {
      var a = analyses[analysisId];
      if (!a) return Promise.reject(new Error("找不到這次的分析結果，請重新分析"));
      var scores = {}, absolute = {}; KEYS.forEach(function (k) { scores[k] = a.indicators[k].score; absolute[k] = a.indicators[k].absolute || null; });
      var rec = { id: "u" + Date.now(), takenAt: a.takenAt, source: a.source, note: (a.source === "photo" ? "相簿照片" : "前鏡頭 · 自然光") + (a.lighting.uneven ? " · 光線不均" : ""), unevenLight: a.lighting.uneven, overall: a.overall, scores: scores, absolute: absolute };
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

    sendContact: function () { return wait({ delivered: false }); },

    auth: (function () {
      var USERS = P + "users.v1", SESSION = P + "session.v1", MAILRE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
      function fail(m) { return Promise.reject(new Error(m)); }
      function all() { var u = read(USERS, {}); return u && typeof u === "object" ? u : {}; }
      function cur() { var e = read(SESSION, null), u = all(); return typeof e === "string" && u[e] ? u[e] : null; }
      function pub(u) { return u ? { id: "local-" + u.email, email: u.email, name: u.name, avatar: u.avatar || null, profile: u.profile || {} } : null; }
      function put(u) { var a = all(); a[u.email] = u; if (!write(USERS, a)) throw new Error("這個瀏覽器無法儲存帳號資料"); return pub(u); }
      function hash(pw) {
        if (window.crypto && crypto.subtle && window.TextEncoder) {
          return crypto.subtle.digest("SHA-256", new TextEncoder().encode("skinlens:" + pw)).then(function (b) {
            return Array.prototype.map.call(new Uint8Array(b), function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
          });
        }
        return Promise.resolve("plain:" + pw);
      }
      function need() { var u = cur(); return u ? Promise.resolve(u) : fail("請先登入"); }
      function square(file) {
        return new Promise(function (resolve, reject) {
          var url = URL.createObjectURL(file), img = new Image();
          img.onload = function () {
            try {
              var s = Math.min(img.naturalWidth, img.naturalHeight), c = document.createElement("canvas"); c.width = c.height = 256;
              c.getContext("2d").drawImage(img, (img.naturalWidth - s) / 2, (img.naturalHeight - s) / 2, s, s, 0, 0, 256, 256);
              resolve(c.toDataURL("image/jpeg", .88));
            } catch (e) { reject(new Error("讀不到這張照片，請改用 JPG 或 PNG")); }
            URL.revokeObjectURL(url);
          };
          img.onerror = function () { URL.revokeObjectURL(url); reject(new Error("讀不到這張照片，請改用 JPG 或 PNG")); };
          img.src = url;
        });
      }
      return {
        me: function () { return wait(pub(cur()), 50); },
        register: function (email, password, name) {
          email = (email || "").trim().toLowerCase();
          if (!MAILRE.test(email)) return fail("Email 格式不正確");
          if ((password || "").length < 8) return fail("密碼至少 8 個字元");
          if (all()[email]) return fail("這個 Email 已經註冊過了，請直接登入");
          return hash(password).then(function (h) {
            var u = put({ email: email, name: (name || "").trim().slice(0, 30) || email.split("@")[0], pw: h, profile: {}, avatar: null });
            write(SESSION, email); return wait(u);
          });
        },
        login: function (email, password) {
          email = (email || "").trim().toLowerCase();
          var u = all()[email];
          return hash(password || "").then(function (h) {
            if (!u || u.pw !== h) throw new Error("Email 或密碼錯誤");
            write(SESSION, email); return wait(pub(u));
          });
        },
        logout: function () { try { localStorage.removeItem(SESSION); } catch (e) {} return wait(null, 50); },
        updateProfile: function (d) {
          return need().then(function (u) {
            if ("name" in d) { var n = (d.name || "").trim(); if (n.length < 1 || n.length > 30) throw new Error("名稱請填 1~30 個字"); u.name = n; }
            if ("age" in d || "gender" in d || "skin_type" in d) {
              var p = Object.assign({}, u.profile);
              if ("age" in d) delete p.age;
              if ("gender" in d) delete p.gender;
              if ("skin_type" in d) delete p.skin_type;
              if (d.age !== "" && d.age != null) { var a = parseInt(d.age, 10); if (!(a >= 10 && a <= 99)) throw new Error("年齡請填 10~99"); p.age = a; }
              if (["F", "M", "other"].indexOf(d.gender) > -1) p.gender = d.gender;
              if (["oily", "dry", "combination", "normal", "sensitive"].indexOf(d.skin_type) > -1) p.skin_type = d.skin_type;
              u.profile = p;
            }
            return wait(put(u));
          });
        },
        changePassword: function (current, next) {
          return need().then(function (u) {
            return hash(current || "").then(function (h) {
              if (h !== u.pw) throw new Error("目前的密碼不正確");
              if ((next || "").length < 8) throw new Error("新密碼至少 8 個字元");
              return hash(next).then(function (h2) { u.pw = h2; put(u); return wait({ ok: true }); });
            });
          });
        },
        uploadAvatar: function (file) { return need().then(function (u) { return square(file).then(function (d) { u.avatar = d; return wait(put(u)); }); }); },
        deleteAvatar: function () { return need().then(function (u) { u.avatar = null; return wait(put(u)); }); },
        deleteData: function () {
          return need().then(function (u) {
            var recs = allRecords(), n = recs.length;   // 紀錄全部隱藏 / 刪除、頭像移除 (帳號保留)
            write(HIDE, recs.map(function (r) { return r.id; }).filter(function (id) { return /^s\d$/.test(id); }).concat(hidden()));
            try { localStorage.removeItem(STORE); } catch (e) {}
            u.avatar = null;
            return wait({ deleted: n, user: put(u) });
          });
        }
      };
    })()
  };

};
