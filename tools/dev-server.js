// 前端開發工具：在本機提供原型網頁與模擬 API（或用 PROXY 轉給 Flask）。不會部署，正式後端是 skinlens/ 的 Flask。
const http = require("http"), https = require("https"), fs = require("fs"), path = require("path");

const ROOT = path.join(__dirname, "..", "src");
const PORT = +process.env.PORT || 8080;
const USE_API = process.env.API !== "0";
const FAIL = process.env.FAIL || "";
const PROXY = process.env.PROXY ? new URL(process.env.PROXY) : null;
const POSE = process.env.POSE_LIB ? "pose: { lib: " + JSON.stringify(process.env.POSE_LIB) + ", wasm: " + JSON.stringify(process.env.POSE_WASM || "") + ", model: " + JSON.stringify(process.env.POSE_MODEL || "") + " }" : null;
const PROXIED = /^\/(api\/|login|register|logout|account|static\/|models\/)/;
const KEYS = ["spots", "wrinkles", "texture", "pores", "brownSpots", "redAreas"];
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".webmanifest": "application/manifest+json" };

const analyses = new Map();
let records = [];

const level = v => (v < 20 ? 0 : v < 40 ? 1 : v < 60 ? 2 : v < 80 ? 3 : 4);
const overall = v => Math.round(100 - v.reduce((a, b) => a + b, 0) / v.length * 0.83);

function send(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(body == null ? "" : JSON.stringify(body));
}
function readBody(req) {
  return new Promise(r => { const c = []; req.on("data", d => c.push(d)); req.on("end", () => r(Buffer.concat(c))); });
}

async function api(req, res, url) {
  if (FAIL && url.pathname.startsWith("/api/" + FAIL)) return send(res, 503, { code: "unavailable", message: "分析服務暫時忙碌，請稍後再試" });

  if (req.method === "POST" && url.pathname === "/api/analyses") {
    const body = await readBody(req);
    if (!body.length) return send(res, 400, { code: "image_required", message: "需要一張照片才能分析" });
    const base = [52, 28, 22, 88, 9, 62].map(b => Math.max(0, Math.min(100, Math.round(b + (Math.random() - 0.5) * 16))));
    const a = {
      id: "an_" + Date.now().toString(36), takenAt: new Date().toISOString(), source: /name="source"[^\r\n]*\r?\n\r?\ncamera/.test(body.toString("latin1")) ? "camera" : "photo",
      demo: true, overall: overall(base),
      indicators: Object.fromEntries(KEYS.map((k, i) => [k, { score: 100 - base[i], level: level(base[i]) }])),   // 分數越高越好
      lighting: { uneven: Math.random() < 0.4, brighterSide: "left", stops: 1.1 },
      regions: { spots: [[36, 32], [58, 24], [70, 44]], redAreas: [[28, 54], [74, 52]], pores: [[50, 54], [45, 60]] }
    };
    analyses.set(a.id, a);
    return send(res, 201, a);
  }
  if (req.method === "GET" && url.pathname === "/api/records") return send(res, 200, { records });
  if (req.method === "POST" && url.pathname === "/api/records") {
    let j; try { j = JSON.parse(await readBody(req)); } catch (e) { return send(res, 400, { code: "bad_json", message: "格式不正確" }); }
    const a = analyses.get(j.analysisId);
    if (!a) return send(res, 404, { code: "analysis_not_found", message: "找不到這次的分析結果，請重新分析" });
    const rec = { id: "rec_" + Date.now().toString(36), takenAt: a.takenAt, source: a.source, note: (a.source === "photo" ? "相簿照片" : "前鏡頭 · 自然光") + (a.lighting.uneven ? " · 光線不均" : ""), unevenLight: a.lighting.uneven, overall: a.overall, scores: Object.fromEntries(KEYS.map(k => [k, a.indicators[k].score])) };
    records.unshift(rec);
    return send(res, 201, rec);
  }
  const m = url.pathname.match(/^\/api\/records\/([^/]+)$/);
  if (req.method === "DELETE" && m) {
    const n = records.length; records = records.filter(r => r.id !== decodeURIComponent(m[1]));
    return n === records.length ? send(res, 404, { code: "record_not_found", message: "這筆紀錄已經不存在" }) : send(res, 204);
  }
  if (req.method === "POST" && url.pathname === "/api/contact") {
    let j; try { j = JSON.parse(await readBody(req)); } catch (e) { j = {}; }
    if (!j.email || !j.message) return send(res, 422, { code: "invalid", message: "請填寫 Email 和內容" });
    return send(res, 202, { received: true });
  }
  send(res, 404, { code: "not_found", message: "找不到這個 API" });
}

function proxy(req, res) {
  const lib = PROXY.protocol === "https:" ? https : http;
  const out = lib.request({ host: PROXY.hostname, port: PROXY.port || (lib === https ? 443 : 80), path: req.url, method: req.method,
    headers: { ...req.headers, host: PROXY.host } }, up => {
    const h = { ...up.headers };
    if (h.location) h.location = h.location.replace(PROXY.origin, "");
    res.writeHead(up.statusCode, h);
    up.pipe(res);
  });
  out.on("error", e => send(res, 502, { error: "連不上 Flask：" + e.message }));
  req.pipe(out);
}

http.createServer((req, res) => {
  const url = new URL(req.url, "http://localhost");
  if (PROXY && PROXIED.test(url.pathname)) return proxy(req, res);
  if (url.pathname.startsWith("/api/")) return api(req, res, url).catch(e => send(res, 500, { code: "server_error", message: e.message }));
  let rel;
  try { rel = decodeURIComponent(url.pathname === "/" ? "/index.html" : url.pathname); } catch (e) { res.writeHead(400); return res.end("Bad request"); }
  const file = path.join(ROOT, rel);
  if (file !== ROOT && !file.startsWith(ROOT + path.sep)) { res.writeHead(403); return res.end(); }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); return res.end("Not found"); }
    if (file.endsWith(path.join("js", "config.js"))) {
      if (PROXY) data = Buffer.from(data.toString().replace('apiBase: ""', 'apiBase: "/api"').replace('pose: { lib: "", wasm: "", model: "" }', POSE || 'pose: { lib: "", wasm: "", model: "" }'));
      else if (USE_API) data = Buffer.from(data.toString().replace('apiBase: ""', 'apiBase: "/api"').replace('apiStyle: "flask"', 'apiStyle: "spec"'));
    }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    res.end(data);
  });
}).listen(PORT, () => console.log("SkinLens dev server: http://localhost:" + PORT + (PROXY ? "  (Flask: " + PROXY.origin + ")" : USE_API ? "  (API: /api)" : "  (mock in browser)")));
