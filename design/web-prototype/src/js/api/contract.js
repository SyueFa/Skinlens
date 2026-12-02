window.SL = window.SL || {};

SL.contract = (function () {
  var KEYS = ["spots", "wrinkles", "texture", "pores", "brownSpots", "redAreas"];

  function fail(what) { throw new Error("回應格式不正確：" + what); }
  function num(v, what, lo, hi) {
    if (typeof v !== "number" || !Number.isFinite(v) || v < lo || v > hi) fail(what);
    return v;
  }
  function date(v, what) {
    var d = new Date(v);
    if (isNaN(d.getTime())) fail(what);
    return d;
  }
  function points(a) {
    return Array.isArray(a) ? a.filter(function (p) { return Array.isArray(p) && p.length === 2 && p.every(function (n) { return typeof n === "number" && Number.isFinite(n); }); }).slice(0, 12) : [];
  }

  function strs(a, n) { return Array.isArray(a) ? a.filter(function (s) { return typeof s === "string" && s; }).slice(0, n) : []; }
  function advice(raw) {
    var o = {};
    KEYS.forEach(function (k) {
      var x = raw && raw[k]; if (!x) return;
      o[k] = {
        tips: strs(x.tips, 6),
        personal: Array.isArray(x.personal) ? x.personal.filter(function (p) { return Array.isArray(p) && typeof p[0] === "string" && typeof p[1] === "string"; }).slice(0, 6).map(function (p) { return [p[0], p[1]]; }) : [],
        doctor: typeof x.doctor === "string" ? x.doctor : ""
      };
    });
    return o;
  }

  function abs(x) { return x && typeof x.name === "string" && typeof x.value === "number" && Number.isFinite(x.value) ? { name: x.name, value: x.value, unit: typeof x.unit === "string" ? x.unit : "" } : null; }
  function absAll(raw) { var o = {}; KEYS.forEach(function (k) { o[k] = abs(raw && raw[k]); }); return o; }

  var API_ORIGIN = null;
  try { if (/^https?:\/\//.test(SL.config.apiBase || "")) API_ORIGIN = new URL(SL.config.apiBase).origin + "/"; } catch (e) {}
  function img(u) { return typeof u === "string" && (/^(data:image\/(png|jpeg|webp);base64,|\/(?!\/)|https:\/\/)/.test(u) || u.indexOf(location.origin + "/") === 0 || (API_ORIGIN && u.indexOf(API_ORIGIN) === 0)) ? u : null; }

  function analysis(raw) {
    if (!raw || typeof raw.id !== "string") fail("id");
    var ind = {};
    KEYS.forEach(function (k) {
      var i = raw.indicators && raw.indicators[k];
      if (!i) fail("indicators." + k);
      ind[k] = { score: num(i.score, k + ".score", 0, 100), level: Number.isInteger(i.level) ? num(i.level, k + ".level", 0, 4) : fail(k + ".level"),
        count: typeof i.count === "number" && i.count >= 0 ? i.count : null, countName: typeof i.countName === "string" ? i.countName : "", absolute: abs(i.absolute) };
    });
    var l = raw.lighting || {};
    return {
      id: raw.id,
      takenAt: date(raw.takenAt, "takenAt"),
      source: raw.source === "photo" ? "photo" : "camera",
      demo: !!raw.demo,
      overall: num(raw.overall, "overall", 0, 100),
      indicators: ind,
      lighting: { uneven: !!l.uneven, brighterSide: l.brighterSide === "right" || l.brighterSide === "left" ? l.brighterSide : null, stops: Number.isFinite(+l.stops) ? +l.stops : 0 },
      regions: (function () { var o = {}; KEYS.forEach(function (k) { o[k] = points(raw.regions && raw.regions[k]); }); return o; })(),
      warnings: Array.isArray(raw.warnings) ? raw.warnings.filter(function (w) { return typeof w === "string"; }).slice(0, 8) : [],
      overlays: (function () { var o = {}; KEYS.forEach(function (k) { var u = img(raw.overlays && raw.overlays[k]); if (u) o[k] = u; }); return o; })(),
      photo: img(raw.photo),
      summary: typeof raw.summary === "string" ? raw.summary : "",
      advice: advice(raw.advice),
      priorities: Array.isArray(raw.priorities) ? raw.priorities.filter(function (p) { return p && KEYS.indexOf(p.key) > -1; }).slice(0, 3).map(function (p) { return { key: p.key, why: typeof p.why === "string" ? p.why : "" }; }) : null,
      saved: !!raw.saved,
      canSave: raw.canSave !== false
    };
  }

  function record(raw) {
    if (!raw || typeof raw.id !== "string") fail("id");
    var scores = {};
    KEYS.forEach(function (k) { scores[k] = num(raw.scores && raw.scores[k], "scores." + k, 0, 100); });
    return {
      id: raw.id,
      takenAt: date(raw.takenAt, "takenAt"),
      source: raw.source === "photo" ? "photo" : "camera",
      note: typeof raw.note === "string" ? raw.note : "",
      unevenLight: !!raw.unevenLight,
      overall: num(raw.overall, "overall", 0, 100),
      scores: scores,
      absolute: absAll(raw.absolute)
    };
  }

  function records(list) {
    if (!Array.isArray(list)) fail("records");
    return list.map(record).sort(function (a, b) { return b.takenAt - a.takenAt; });
  }

  function user(raw) {
    if (!raw) return null;
    if (typeof raw.id !== "string" || typeof raw.email !== "string") fail("user");
    var p = raw.profile || {};
    return {
      id: raw.id, email: raw.email,
      name: typeof raw.name === "string" && raw.name ? raw.name : raw.email.split("@")[0],
      avatar: img(raw.avatar),
      editable: "avatar" in raw,
      profile: { age: typeof p.age === "number" ? p.age : null, gender: ["F", "M", "other"].indexOf(p.gender) > -1 ? p.gender : "", skinType: typeof p.skin_type === "string" ? p.skin_type : "" }
    };
  }

  return { KEYS: KEYS, analysis: analysis, record: record, records: records, user: user };
})();
