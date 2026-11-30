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

  function analysis(raw) {
    if (!raw || typeof raw.id !== "string") fail("id");
    var ind = {};
    KEYS.forEach(function (k) {
      var i = raw.indicators && raw.indicators[k];
      if (!i) fail("indicators." + k);
      ind[k] = { score: num(i.score, k + ".score", 0, 100), level: num(i.level, k + ".level", 0, 4) };
    });
    var l = raw.lighting || {};
    return {
      id: raw.id,
      takenAt: date(raw.takenAt, "takenAt"),
      source: raw.source === "photo" ? "photo" : "camera",
      demo: !!raw.demo,
      overall: num(raw.overall, "overall", 0, 100),
      indicators: ind,
      lighting: { uneven: !!l.uneven, brighterSide: l.brighterSide === "right" ? "right" : "left", stops: Number(l.stops) || 0 },
      regions: { spots: points(raw.regions && raw.regions.spots), redAreas: points(raw.regions && raw.regions.redAreas), pores: points(raw.regions && raw.regions.pores) }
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
      scores: scores
    };
  }

  function records(list) {
    if (!Array.isArray(list)) fail("records");
    return list.map(record).sort(function (a, b) { return b.takenAt - a.takenAt; });
  }

  return { KEYS: KEYS, analysis: analysis, record: record, records: records };
})();
