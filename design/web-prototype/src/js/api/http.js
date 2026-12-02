window.SL = window.SL || {};

SL.apiHttp = function (base) {
  base = base.replace(/\/$/, "");

  function ApiError(status, message) { var e = new Error(message); e.status = status; return e; }

  function req(method, path, body) {
    var form = typeof FormData !== "undefined" && body instanceof FormData;
    return fetch(base + path, {
      method: method,
      credentials: "include",
      headers: form || !body ? { Accept: "application/json" } : { Accept: "application/json", "Content-Type": "application/json" },
      body: !body ? undefined : form ? body : JSON.stringify(body)
    }).then(function (r) {
      if (r.status === 204) return null;
      return r.json().catch(function () { return null; }).then(function (j) {
        if (!r.ok) throw ApiError(r.status, (j && j.message) || "伺服器暫時無法回應（" + r.status + "）");
        return j;
      });
    }, function () { throw ApiError(0, "連不上伺服器，請確認網路後再試一次"); });
  }

  return {
    capabilities: { demo: false, resetDemo: false, sample: false, contact: true, autoSave: false, accounts: false },

    analyze: function (input) {
      if (!input.file) return Promise.reject(ApiError(400, "需要一張照片才能分析"));
      var f = new FormData();
      f.append("image", input.file);
      f.append("source", input.source);
      ["eyesClosed", "left", "right"].forEach(function (k) { var x = input.frames && input.frames[k]; if (x instanceof Blob && x !== input.file) f.append("frame_" + k, x); });
      return req("POST", "/analyses", f);
    },

    listRecords: function () { return req("GET", "/records").then(function (j) { return j && j.records; }); },

    saveRecord: function (analysisId) {
      return req("POST", "/records", { analysisId: analysisId }).then(function (rec) { return { record: rec, persisted: true }; });
    },

    deleteRecord: function (id) { return req("DELETE", "/records/" + encodeURIComponent(id)); },

    sendContact: function (form) { return req("POST", "/contact", form).then(function () { return { delivered: true }; }); }
  };
};
