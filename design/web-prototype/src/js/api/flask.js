window.SL = window.SL || {};

SL.apiFlask = function (base) {
  base = base.replace(/\/$/, "");
  var KEYMAP = { spots: "spots", wrinkles: "wrinkles", texture: "texture", pores: "pores", brown_spots: "brownSpots", red_areas: "redAreas" };
  var LIGHTING = { standard: "一般光線", uv: "UV 光源" };
  var SOURCE = { camera: "前鏡頭", photo: "相簿照片" };

  // 網頁相機拍的照片沒有 EXIF，從瀏覽器資訊推測裝置，紀錄才能提醒「兩次用不同手機拍」
  function deviceLabel() {
    var ua = navigator.userAgent, android = ua.match(/Android [\d.]+; ([^;)]+?)(?: Build|\))/);
    if (android && android[1] !== "K") return android[1].trim();
    if (/iPhone/.test(ua)) return "iPhone";
    if (/iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "iPad";
    if (/Android/.test(ua)) return "Android";
    return /Mac/.test(ua) ? "Mac 網路攝影機" : /Windows/.test(ua) ? "Windows 網路攝影機" : null;
  }
  var cache = {}, pending = {};      // pending[分析 id] = {token, file}：按「儲存」時要送回後端 (分析時後端不留任何東西)
  var raw = {};                     // raw[分析 id] = 後端原始回傳 (拿掉圖片和 save_token)，給 AI 小幫手的 report 欄位用 (規則.md §8)

  function forAgent(r) {
    var o = JSON.parse(JSON.stringify(r || {}));
    ["original", "preprocessed", "regions_preview", "save_token"].forEach(function (k) { delete o[k]; });
    (o.indicators || []).forEach(function (i) { delete i.overlay; });
    (o.sides || []).forEach(function (s) { delete s.original; delete s.overlays; });   // 側臉只留量測值
    return o;
  }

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
    var q = r.quality || {}, warnings = Array.isArray(q.warnings) ? q.warnings : [], ind = {}, overlays = {}, advice = {};
    (r.indicators || []).forEach(function (i) {
      var k = KEYMAP[i.key]; if (!k) return;
      ind[k] = { score: i.score, level: i.level, count: i.count, countName: i.count_name, absolute: i.absolute };          // 後端算好的 0–100 分，越高越好
      if (i.overlay) overlays[k] = abs(i.overlay);
      advice[k] = { tips: i.advice, personal: i.personal, doctor: i.doctor };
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
      advice: advice,
      priorities: Array.isArray(r.priorities) ? r.priorities.map(function (p) { return { key: KEYMAP[p.key], why: p.why }; }).filter(function (p) { return p.key; }) : null,
      saved: !!r.saved_to_history,
      canSave: !!(r.can_save && r.save_token)
    };
    return a;
  }

  function toRecord(h) {
    var scores = {};
    Object.keys(KEYMAP).forEach(function (k) { scores[KEYMAP[k]] = h.scores && h.scores[k]; });   // 後端給的就是 0–100 分 (越高越好)
    return {
      id: h.id,
      takenAt: h.created_at,
      source: h.source === "photo" ? "photo" : "camera",
      note: [h.device || SOURCE[h.source] || "未記錄裝置", LIGHTING[h.lighting] || h.lighting, h.uneven_light ? "光線不均" : ""].filter(Boolean).join(" · "),
      unevenLight: !!h.uneven_light,
      overall: h.overall_score,
      scores: scores,
      absolute: (function () { var o = {}; Object.keys(KEYMAP).forEach(function (k) { o[KEYMAP[k]] = h.absolute && h.absolute[k]; }); return o; })()
    };
  }

  return Object.assign(api, {
    // autoSave: false → 報告頁顯示「存到我的紀錄」，按了才存 (會員才能存；存了會保留原圖)
    capabilities: { demo: false, resetDemo: false, sample: false, contact: true, autoSave: false, accounts: true },

    analyze: function (input) {
      if (!input.file) return Promise.reject(ApiError(400, "需要一張照片才能分析"));
      // 和 Flask 網站的拍照流程一樣：file = 閉眼照 (連拍第一張)、bursts = 其他連拍、frames = 睜眼影格 (眼白校色)、sides = 左右轉
      var fr = input.frames || {}, f = new FormData(), original = fr.eyesClosed || input.file;
      if (fr.eyesClosed) {
        f.append("file", fr.eyesClosed);
        (fr.bursts || []).forEach(function (b) { f.append("bursts", b); });
        var open = fr.open && fr.open.length ? fr.open : input.file !== fr.eyesClosed ? [input.file] : [];
        open.forEach(function (b) { f.append("frames", b); });
      } else f.append("file", input.file);
      if (fr.left) f.append("sides", fr.left);
      if (fr.right) f.append("sides", fr.right);
      if (fr.eyesClosed) {
        var info = function (b) { return b && b.slCapture ? b.slCapture : null; };
        f.append("capture", JSON.stringify({ still: info(fr.eyesClosed), bursts: (fr.bursts || []).map(info),
          sides: [fr.left, fr.right].filter(Boolean).map(info), video: fr.eyesClosed.slVideo || null }));
      }
      f.append("lighting", "standard");
      f.append("source", input.source === "camera" ? "camera" : "photo");
      if (input.source === "camera" && deviceLabel()) f.append("device", deviceLabel());   // 相簿照片由後端讀 EXIF
      return req("POST", "/analyze", f).then(function (r) {
        var copy = forAgent(r), a = toAnalysis(r, input.source);   // 先從原始回傳建立聊天用副本 (規則.md §8)
        cache = {}; pending = {}; raw = {};
        cache[a.id] = a; raw[a.id] = copy;
        if (a.canSave) pending[a.id] = { token: r.save_token, file: original };
        return a;
      });
    },

    reset: function () { cache = {}; pending = {}; raw = {}; },

    agentReport: function (id) { return raw[id] || null; },

    getRecord: function (id) {
      return req("GET", "/history/" + encodeURIComponent(id)).then(function (r) {
        var copy = forAgent(r), a = toAnalysis(r, r.source === "photo" ? "photo" : "camera");
        a.id = r.id || id; a.canSave = false; a.takenAt = r.created_at || a.takenAt;
        raw[a.id] = copy;
        return a;
      });
    },

    listRecords: function () {
      // UV 光源的紀錄只有紫外線色斑、紫質兩項，沒有原型要的 6 項；放進來會讓整個列表驗證失敗，所以略過
      return req("GET", "/history").then(function (list) {
        return Array.isArray(list) ? list.filter(function (h) { return Object.keys(KEYMAP).every(function (k) { return h.scores && typeof h.scores[k] === "number"; }); }).map(toRecord) : list;
      });
    },

    // 存到我的紀錄：送回分析時拿到的簽章 (token) 與當初那張照片，後端驗證是同一個會員、同一張照片才寫入 (含原圖)
    saveRecord: function (analysisId) {
      var a = cache[analysisId], p = pending[analysisId];
      if (!a || !p) return Promise.reject(ApiError(400, "要先登入再分析，才能存到我的紀錄"));
      var f = new FormData();
      f.append("token", p.token);
      f.append("file", p.file, p.file.name || "photo.jpg");
      return req("POST", "/history", f).then(function (r) {
        delete pending[analysisId]; a.canSave = false;
        var scores = {}, absolute = {};
        Object.keys(a.indicators).forEach(function (k) { scores[k] = a.indicators[k].score; absolute[k] = a.indicators[k].absolute || null; });
        var note = [(a.source === "camera" && deviceLabel()) || SOURCE[a.source], LIGHTING.standard, a.lighting.uneven ? "光線不均" : ""].filter(Boolean).join(" · ");
        return { record: { id: r.id, takenAt: r.created_at || a.takenAt, source: a.source, note: note, unevenLight: a.lighting.uneven, overall: a.overall, scores: scores, absolute: absolute }, persisted: true };
      });
    },

    deleteRecord: function (id) { return req("DELETE", "/history/" + encodeURIComponent(id)); },

    // 聯絡表單：後端存到資料庫 (管理員讀)，回傳 delivered: true
    sendContact: function (d) { return req("POST", "/contact", { name: d.name, email: d.email, topic: d.topic, message: d.message }); },

    auth: {
      me: function () { return req("GET", "/auth/me").then(user); },
      login: function (email, password) { return req("POST", "/auth/login", { email: email, password: password }).then(user); },
      register: function (email, password, name) { return req("POST", "/auth/register", { email: email, password: password, name: name }).then(user); },
      logout: function () { return req("POST", "/auth/logout").then(function () { return null; }); },
      updateProfile: function (d) { return req("PUT", "/auth/profile", d).then(user); },
      changePassword: function (cur, next) { return req("PUT", "/auth/password", { current: cur, new: next }); },
      uploadAvatar: function (file) { var f = new FormData(); f.append("avatar", file); return req("PUT", "/auth/avatar", f).then(user); },
      deleteAvatar: function () { return req("DELETE", "/auth/avatar").then(user); },
      // 刪除我的所有資料：全部分析紀錄 (含照片) 與頭像，帳號保留
      deleteData: function () { return req("DELETE", "/auth/data").then(function (j) { return { deleted: j.deleted, user: user(j) }; }); }
    }
  });
};
