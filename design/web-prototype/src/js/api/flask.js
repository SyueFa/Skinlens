window.SL = window.SL || {};

SL.apiFlask = function (base) {
  base = base.replace(/\/$/, "");
  var KEYMAP = { spots: "spots", wrinkles: "wrinkles", texture: "texture", pores: "pores", brown_spots: "brownSpots", red_areas: "redAreas" };
  var LIGHTING = { standard: "一般光線", uv: "UV 光源" };
  var SOURCE = { camera: "前鏡頭", photo: "相簿照片" };

  // 網頁相機拍的照片沒有 EXIF，從瀏覽器資訊推測裝置 (同 skinlens/static/js/capture.js)，紀錄才能提醒「兩次用不同手機拍」
  function deviceLabel() {
    var ua = navigator.userAgent, android = ua.match(/Android [\d.]+; ([^;)]+?)(?: Build|\))/);
    if (android && android[1] !== "K") return android[1].trim();
    if (/iPhone/.test(ua)) return "iPhone";
    if (/iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "iPad";
    if (/Android/.test(ua)) return "Android";
    return /Mac/.test(ua) ? "Mac 網路攝影機" : /Windows/.test(ua) ? "Windows 網路攝影機" : null;
  }
  var cache = {};

  function ApiError(status, message) { var e = new Error(message); e.status = status; return e; }

  var api = {};

  function req(method, path, body) {
    var h = { Accept: "application/json" }, isForm = body instanceof FormData;
    if (body && !isForm) h["Content-Type"] = "application/json";
    return fetch(base + path, {
      method: method, credentials: "include", headers: h,
      body: body ? (isForm ? body : JSON.stringify(body)) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return null; }).then(function (j) {
        if (r.status === 401 && path.indexOf("/auth/login") !== 0 && api.onUnauthorized) api.onUnauthorized();
        if (!r.ok) throw ApiError(r.status, (j && (j.message || j.error)) || (r.status === 413 ? "檔案太大了，請換一張較小的照片" : "伺服器暫時無法回應（" + r.status + "）"));
        return j;
      });
    }, function () { throw ApiError(0, "連不上伺服器，請確認網路後再試一次"); });
  }

  var origin = /^https?:\/\//.test(base) ? new URL(base).origin : "";
  function abs(u) { return typeof u === "string" && origin && u.charAt(0) === "/" && u.charAt(1) !== "/" ? origin + u : u; }
  function user(j) { var u = j && j.user; if (u && "avatar" in u) u.avatar = abs(u.avatar); return u; }

  function toAnalysis(r, source) {
    var q = r.quality || {}, warnings = Array.isArray(q.warnings) ? q.warnings : [], ind = {}, overlays = {};
    (r.indicators || []).forEach(function (i) {
      var k = KEYMAP[i.key]; if (!k) return;
      ind[k] = { score: i.severity, level: i.level };
      if (i.overlay) overlays[k] = abs(i.overlay);
    });
    var id = r.analysis_id || "local-" + Date.now().toString(36);
    var a = {
      id: id,
      takenAt: new Date().toISOString(),
      source: source,
      demo: false,
      overall: r.overall_score,
      indicators: ind,
      lighting: { uneven: q.light_uneven != null ? !!q.light_uneven : warnings.some(function (w) { return /光線不均/.test(w); }),
                  brighterSide: q.light_brighter_side || null, stops: q.light_lr_stops || 0 },
      regions: {},
      warnings: warnings,
      overlays: overlays,
      photo: abs(r.preprocessed || r.original) || null,
      summary: r.summary || "",
      saved: !!r.saved_to_history
    };
    cache[id] = a;
    return a;
  }

  function toRecord(h) {
    var scores = {};
    Object.keys(KEYMAP).forEach(function (k) { var s = h.scores && h.scores[k]; scores[KEYMAP[k]] = typeof s === "number" ? Math.round((100 - s) * 10) / 10 : s; });
    return {
      id: h.id,
      takenAt: h.created_at,
      source: h.source === "photo" ? "photo" : "camera",
      note: [h.device || SOURCE[h.source] || "未記錄裝置", LIGHTING[h.lighting] || h.lighting, h.uneven_light ? "光線不均" : ""].filter(Boolean).join(" · "),
      unevenLight: !!h.uneven_light,
      overall: h.overall_score,
      scores: scores
    };
  }

  return Object.assign(api, {
    capabilities: { demo: false, resetDemo: false, sample: false, contact: false, autoSave: true, accounts: true },

    analyze: function (input) {
      if (!input.file) return Promise.reject(ApiError(400, "需要一張照片才能分析"));
      var fr = input.frames || {}, f = new FormData();
      if (fr.eyesClosed) { f.append("file", fr.eyesClosed); f.append("frames", input.file); }
      else f.append("file", input.file);
      if (fr.left) f.append("sides", fr.left);
      if (fr.right) f.append("sides", fr.right);
      f.append("lighting", "standard");
      f.append("source", input.source === "camera" ? "camera" : "photo");
      if (input.source === "camera" && deviceLabel()) f.append("device", deviceLabel());   // 相簿照片由後端讀 EXIF
      return req("POST", "/analyze", f).then(function (r) { return toAnalysis(r, input.source); });
    },

    listRecords: function () {
      // UV 光源的紀錄只有紫外線色斑、紫質兩項，沒有原型要的 6 項；放進來會讓整個列表驗證失敗，所以略過
      return req("GET", "/history").then(function (list) {
        return Array.isArray(list) ? list.filter(function (h) { return Object.keys(KEYMAP).every(function (k) { return h.scores && typeof h.scores[k] === "number"; }); }).map(toRecord) : list;
      });
    },

    saveRecord: function (analysisId) {
      var a = cache[analysisId];
      if (!a || !a.saved) return Promise.reject(ApiError(401, "登入後分析，結果才會自動存到我的紀錄"));
      var scores = {};
      Object.keys(a.indicators).forEach(function (k) { scores[k] = a.indicators[k].score; });
      return Promise.resolve({ record: { id: a.id, takenAt: a.takenAt, source: a.source, note: "", unevenLight: a.lighting.uneven, overall: a.overall, scores: scores }, persisted: true });
    },

    deleteRecord: function (id) { return req("DELETE", "/history/" + encodeURIComponent(id)); },

    sendContact: function () { return Promise.reject(ApiError(501, "線上表單尚未開放，請直接寫信給我們")); },

    auth: {
      me: function () { return req("GET", "/auth/me").then(user); },
      login: function (email, password) { return req("POST", "/auth/login", { email: email, password: password }).then(user); },
      register: function (email, password, name) { return req("POST", "/auth/register", { email: email, password: password, name: name }).then(user); },
      logout: function () { return req("POST", "/auth/logout").then(function () { return null; }); },
      updateProfile: function (d) { return req("PUT", "/auth/profile", d).then(user); },
      changePassword: function (cur, next) { return req("PUT", "/auth/password", { current: cur, new: next }); },
      uploadAvatar: function (file) { var f = new FormData(); f.append("avatar", file); return req("PUT", "/auth/avatar", f).then(user); },
      deleteAvatar: function () { return req("DELETE", "/auth/avatar").then(user); }
    }
  });
};
