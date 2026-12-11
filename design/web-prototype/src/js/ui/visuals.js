(function () {
  var root = document.documentElement;
  var dark = matchMedia("(prefers-color-scheme: dark)");
  function isDark() { var t = root.getAttribute("data-theme"); return t ? t === "dark" : dark.matches; }

  var TEXT = "SKINLENS — SEE YOUR SKIN CLEARLY — ";
  var FAM = 'system-ui, -apple-system, "SF Pro Display", "Helvetica Neue", Helvetica, Arial, sans-serif';
  var H = 200, FS = 172, BASE = 160;
  var mc = document.createElement("canvas").getContext("2d");
  mc.font = "700 " + FS + "px " + FAM;
  var W = Math.ceil(mc.measureText(TEXT).width);
  function svg(b) { return 'url("data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + " " + H + '">' + b + "</svg>") + '")'; }
  var T = '<text x="0" y="' + BASE + '" font-family=\'' + FAM + '\' font-weight="700" font-size="' + FS + '"';
  var F = 0;
  function dil(id, r) { return r > 0 ? '<filter id="' + id + '" x="-5%" y="-10%" width="110%" height="120%"><feMorphology operator="dilate" radius="' + r + '"/></filter>' : '<filter id="' + id + '"><feOffset/></filter>'; }
  function ring(id, outer, inner, color, op) {
    return '<filter id="' + id + '" x="-5%" y="-10%" width="110%" height="120%">' +
      (outer > 0 ? '<feMorphology in="SourceAlpha" operator="dilate" radius="' + outer + '" result="a"/>' : '<feOffset in="SourceAlpha" result="a"/>') +
      (inner > 0 ? '<feMorphology in="SourceAlpha" operator="dilate" radius="' + inner + '" result="b"/>' : inner < 0 ? '<feMorphology in="SourceAlpha" operator="erode" radius="' + (-inner) + '" result="b"/>' : '<feOffset in="SourceAlpha" result="b"/>') +
      '<feComposite in="a" in2="b" operator="out" result="r"/><feFlood flood-color="' + color + '" flood-opacity="' + op + '"/><feComposite in2="r" operator="in"/></filter>';
  }
  function edge(d) {
    var sh = d ? ".45" : ".25", rimT = d ? ".3" : ".6", rimB = d ? ".22" : ".45", mid = d ? ".02" : ".06", ol = d ? ".35" : ".09", sp = d ? ".35" : ".7", R = F / 2;
    return svg('<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="' + rimT + '"/><stop offset=".22" stop-color="#fff" stop-opacity="' + mid + '"/><stop offset=".78" stop-color="#fff" stop-opacity="' + mid + '"/><stop offset="1" stop-color="#fff" stop-opacity="' + rimB + '"/></linearGradient>' +
      '<filter id="s" x="-10%" y="-40%" width="120%" height="180%">' + (R > 0 ? '<feMorphology operator="dilate" radius="' + R + '"/>' : '') + '<feGaussianBlur stdDeviation="12"/></filter>' +
      dil("f", R) + ring("o", R + .75, R, "#000", ol) + ring("w", R, R - .9, "#fff", sp) + '</defs>' +
      T + ' fill="#000" fill-opacity="' + sh + '" filter="url(#s)" transform="translate(0 8)">' + TEXT + "</text>" +
      T + ' fill="url(#g)" filter="url(#f)">' + TEXT + "</text>" +
      T + ' fill="#000" filter="url(#o)">' + TEXT + "</text>" +
      T + ' fill="#000" filter="url(#w)">' + TEXT + "</text>");
  }
  var mq = document.getElementById("mq");
  function buildMq() {
    F = innerWidth >= 900 ? 7 : 0;
    mq.style.setProperty("--m", svg('<defs>' + dil("f", F / 2) + '</defs>' + T + ' fill="#000" filter="url(#f)">' + TEXT + "</text>"));
    mq.style.setProperty("--e", edge(isDark()));
  }
  function placeMq() {
    mq.style.top = ""; mq.style.height = "";
    var home = document.getElementById("v-home"), card = home.querySelector(".card"), head = document.querySelector(".bar");
    if (!card || !card.offsetHeight) return;
    var mh = mq.offsetHeight, ct = card.getBoundingClientRect().top - home.getBoundingClientRect().top, hb = head.getBoundingClientRect().bottom;
    var c = mq.offsetTop, maxC = ct - mh / 2 - 64, minC = hb + mh / 2 + 16;
    if (c <= maxC) return;
    if (maxC < minC) { mh = Math.max(64, ct - hb - 96); mq.style.height = mh + "px"; maxC = hb + 16 + mh / 2; }
    mq.style.top = maxC + "px";
  }
  function sizeMq() { placeMq(); var tw = W * mq.clientHeight / H; mq.style.setProperty("--tw", -tw + "px"); mq.style.setProperty("--dur", tw / 60 + "s"); if (GX) GX.resize(); }

  var cv = document.getElementById("field"), ctx = cv.getContext("2d"), w, h, dpr;
  var LOW = matchMedia("(pointer: coarse)").matches || innerWidth < 900;
  var BLOBS = [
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
    var dx = .015 * Math.sin(t * .11 + b.s), dy = .015 * Math.cos(t * .085 + b.s * 1.3);
    return b.p.map(function (q, i) {
      var k = b.s * 3 + i * .7;
      var x = q[0] + dx + .016 * Math.sin(t * .24 + k) + .005 * Math.sin(t * .4 + k * 1.6);
      var y = q[1] + dy + .016 * Math.cos(t * .2 + k * 1.1) + .005 * Math.cos(t * .35 + k * 1.4);
      return [x * w, y * h];
    }).map(function (p, i, a) {
      var n = a.length, l = a[(i - 1 + n) % n], r = a[(i + 1) % n];
      return [p[0] * .8 + (l[0] + r[0]) * .1, p[1] * .8 + (l[1] + r[1]) * .1];
    });
  }
  function path(q, c) {
    var n = q.length; c = c || ctx;
    c.beginPath(); c.moveTo(q[0][0], q[0][1]);
    for (var i = 0; i < n; i++) {
      var p0 = q[(i - 1 + n) % n], p1 = q[i], p2 = q[(i + 1) % n], p3 = q[(i + 2) % n];
      c.bezierCurveTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6, p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]);
    }
    c.closePath();
  }
  var sh = document.createElement("canvas"), shx = sh.getContext("2d"), SQ = 4, FAR = 4000;
  function shadowOf(q) {
    shx.setTransform(1 / SQ, 0, 0, 1 / SQ, 0, 0);
    shx.clearRect(0, 0, sh.width * SQ, sh.height * SQ);
    shx.save();
    shx.translate(-FAR, 0);
    shx.shadowColor = shadow; shx.shadowBlur = (LOW ? 18 : 36) / dpr / SQ;
    shx.shadowOffsetX = FAR / SQ; shx.shadowOffsetY = 8 / dpr / SQ;
    path(q, shx); shx.fillStyle = "#000"; shx.fill();
    shx.restore();
    var m = 48, x0 = w, y0 = h, x1 = 0, y1 = 0;
    q.forEach(function (p) { x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); });
    x0 = Math.max(0, Math.floor((x0 - m) / SQ)); y0 = Math.max(0, Math.floor((y0 - m) / SQ));
    x1 = Math.min(sh.width, Math.ceil((x1 + m) / SQ)); y1 = Math.min(sh.height, Math.ceil((y1 + m) / SQ));
    if (x1 > x0 && y1 > y0) ctx.drawImage(sh, x0, y0, x1 - x0, y1 - y0, x0 * SQ, y0 * SQ, (x1 - x0) * SQ, (y1 - y0) * SQ);
  }
  var alpha, shadow;
  function readTokens() {
    var cs = getComputedStyle(root);
    alpha = +cs.getPropertyValue("--blob-alpha") || .9;
    shadow = cs.getPropertyValue("--blob-shadow").trim();
    buildMq();
  }
  function draw(t) {
    if (GX) GX.dirty();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    BLOBS.forEach(function (b) {
      var q = pts(b, t);
      var g = ctx.createLinearGradient(b.g[0] * w, b.g[1] * h, b.g[2] * w, b.g[3] * h);
      g.addColorStop(0, b.c[0]); g.addColorStop(1, b.c[1]);
      ctx.save();
      ctx.globalAlpha = alpha;
      shadowOf(q);
      path(q); ctx.fillStyle = g; ctx.fill();
      ctx.restore();
      ctx.save();
      path(q); ctx.clip();
      ctx.globalAlpha = .22; ctx.lineWidth = 6; ctx.strokeStyle = "rgba(255,255,255,.6)"; ctx.stroke();
      ctx.restore();
    });
  }
  function resize() {
    dpr = Math.min(devicePixelRatio || 1, LOW ? 1 : 1.5);
    w = innerWidth; h = innerHeight;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    sh.width = Math.ceil(w / SQ); sh.height = Math.ceil(h / SQ);
    if ((innerWidth >= 900 ? 7 : 0) !== F) buildMq();
    draw(clock); sizeMq();
  }

  var GX = (function () {
    var PAD = 28, PADB = 52;
    var c = document.createElement("canvas");
    c.className = "mqgl";
    var gl = c.getContext("webgl", { premultipliedAlpha: true, antialias: false });
    if (!gl) return null;
    var VS = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
    var FSRC = [
      "precision highp float;",
      "uniform sampler2D uBg,uSdf;uniform vec2 uView,uTile;uniform vec4 uBand;uniform float uOff,uSpread,uFat,uDark,uPad,uMqH,uLow;uniform vec3 uBase;",
      "float sd(vec2 t){float x=mod(t.x,uTile.x);vec4 s4=texture2D(uSdf,vec2(x/uTile.x,clamp(t.y/uTile.y,0.,1.)));float v=(s4.r*65280.+s4.a*255.)/65535.;return (v-.5)*2.*uSpread+max(0.,max(-t.y,t.y-uTile.y))-uFat;}",
      "vec3 bg(vec2 q){vec4 c=texture2D(uBg,clamp(q/uView,0.,1.));return c.rgb+uBase*(1.-c.a);}",
      "void main(){",
      " vec2 css=vec2(gl_FragCoord.x,uBand.y*uBand.z-gl_FragCoord.y)/uBand.z;",
      " float k=uTile.y/uMqH;",
      " vec2 t=vec2(css.x*k+uOff,(css.y-uPad)*k);",
      " float d=sd(t)/k;",
      " if(d>40.){gl_FragColor=vec4(0.);return;}",
      " float ds=sd(t-vec2(0.,8.*k))/k;",
      " float md=(uSpread-uFat)/k*.9;",
      " float sh=(1.-smoothstep(-4.,min(26.,md),ds))*step(ds,md)*(uDark>.5?.42:.2);",
      " float a=1.-smoothstep(-.9/uBand.z-.4,.9/uBand.z+.4,d);",
      " if(a<=0.){gl_FragColor=vec4(0.,0.,0.,sh);return;}",
      " float e=3.*k;",
      " vec2 n=normalize(vec2(sd(t+vec2(e,0.))-d*k,sd(t+vec2(0.,e))-d*k)+1e-5);",
      " float edge=1.-clamp(-d/18.,0.,1.);",
      " vec2 off=n*edge*edge*18.;",
      " vec2 page=vec2(css.x,css.y+uBand.x);",
      " vec3 col=uLow>.5?bg(page+off):vec3(bg(page+off*1.25).r,bg(page+off).g,bg(page+off*.75).b);",
      " col=mix(col,vec3(1.),uDark>.5?.05:.07);",
      " vec2 L=normalize(vec2(-1.,-1.));",
      " col+=pow(max(dot(n,L),0.),2.)*pow(edge,3.)*(uDark>.5?.5:.75);",
      " col+=pow(max(dot(n,-L),0.),2.)*pow(edge,4.)*.22;",
      " float rim=smoothstep(-3.4,-1.4,d)*(1.-smoothstep(-1.4,-.1,d));",
      " col=mix(col,vec3(1.),rim*(uDark>.5?.3:.5));",
      " col=mix(col,col*.8,smoothstep(-.9,.6,d)*(uDark>.5?.6:.3));",
      " gl_FragColor=vec4(col*a,a+sh*(1.-a));",
      "}"
    ].join("\n");
    function sh(t, src) { var o = gl.createShader(t); gl.shaderSource(o, src); gl.compileShader(o); return gl.getShaderParameter(o, gl.COMPILE_STATUS) ? o : null; }
    var vs = sh(gl.VERTEX_SHADER, VS), fs = sh(gl.FRAGMENT_SHADER, FSRC);
    if (!vs || !fs) return null;
    var pr = gl.createProgram(); gl.attachShader(pr, vs); gl.attachShader(pr, fs); gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return null;
    gl.useProgram(pr);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    var lp = gl.getAttribLocation(pr, "p"); gl.enableVertexAttribArray(lp); gl.vertexAttribPointer(lp, 2, gl.FLOAT, false, 0, 0);
    var U = {}; ["uBg", "uSdf", "uView", "uTile", "uBand", "uOff", "uSpread", "uFat", "uDark", "uPad", "uMqH", "uLow", "uBase"].forEach(function (n) { U[n] = gl.getUniformLocation(pr, n); });
    function tex(unit) {
      var t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    }
    var tBg = tex(0), tSdf = tex(1);
    gl.uniform1i(U.uBg, 0); gl.uniform1i(U.uSdf, 1);

    var SPREAD = 64, maxT = gl.getParameter(gl.MAX_TEXTURE_SIZE);
    function edt(f, n) {
      var d = new Float64Array(n), v = new Int32Array(n), z = new Float64Array(n + 1), k = 0, q, s;
      v[0] = 0; z[0] = -1e20; z[1] = 1e20;
      for (q = 1; q < n; q++) {
        do { s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]); } while (s <= z[k] && --k > -1);
        k++; v[k] = q; z[k] = s; z[k + 1] = 1e20;
      }
      for (k = 0, q = 0; q < n; q++) { while (z[k + 1] < q) k++; d[q] = (q - v[k]) * (q - v[k]) + f[v[k]]; }
      return d;
    }
    function dist(grid, w, h) {
      var col = new Float64Array(h), row = new Float64Array(w), x, y, r;
      for (x = 0; x < w; x++) { for (y = 0; y < h; y++) col[y] = grid[y * w + x]; r = edt(col, h); for (y = 0; y < h; y++) grid[y * w + x] = r[y]; }
      for (y = 0; y < h; y++) { for (x = 0; x < w; x++) row[x] = grid[y * w + x]; r = edt(row, w); for (x = 0; x < w; x++) grid[y * w + x] = Math.sqrt(r[x]); }
      return grid;
    }
    var tileW = 0, tileH = 0;
    function buildSdf() {
      var w = Math.floor(Math.min(2 * W, maxT - 2)), sc = w / W, h = Math.round(H * sc), M = Math.ceil(SPREAD * sc * 1.25), ww = w + 2 * M;
      var cc = document.createElement("canvas"); cc.width = ww; cc.height = h;
      var x2 = cc.getContext("2d"); x2.scale(sc, sc); x2.fillStyle = "#fff"; x2.font = "700 " + FS + "px " + FAM;
      [-W, 0, W].forEach(function (o) { x2.fillText(TEXT, M / sc + o, BASE); });
      var px = x2.getImageData(0, 0, ww, h).data, N = ww * h, out = new Float64Array(N), inn = new Float64Array(N), al = new Float32Array(N), i;
      for (i = 0; i < N; i++) { al[i] = px[i * 4 + 3] / 255; var on = al[i] > .5; out[i] = on ? 0 : 1e20; inn[i] = on ? 1e20 : 0; }
      dist(out, ww, h); dist(inn, ww, h);
      var f = new Float32Array(N), tmp = new Float32Array(N), x, y, p, w0 = w;
      w = ww;
      for (i = 0; i < N; i++) f[i] = (out[i] - inn[i]) + (al[i] > 0 && al[i] < 1 ? (.5 - al[i]) : 0);
      for (p = 0; p < 2; p++) {
        for (y = 0; y < h; y++) for (x = 0; x < w; x++) { i = y * w + x; tmp[i] = (f[i] * 2 + (x > 0 ? f[i - 1] : f[i]) + (x < w - 1 ? f[i + 1] : f[i])) / 4; }
        for (y = 0; y < h; y++) for (x = 0; x < w; x++) { i = y * w + x; f[i] = (tmp[i] * 2 + (y > 0 ? tmp[i - w] : tmp[i]) + (y < h - 1 ? tmp[i + w] : tmp[i])) / 4; }
      }
      var bytes = new Uint8Array(w0 * h * 2), j = 0;
      for (y = 0; y < h; y++) for (x = M; x < M + w0; x++) {
        var q = Math.max(0, Math.min(65535, Math.round((f[y * ww + x] / sc / SPREAD * .5 + .5) * 65535)));
        bytes[j++] = q >> 8; bytes[j++] = q & 255;
      }
      w = w0;
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tSdf);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE_ALPHA, w, h, 0, gl.LUMINANCE_ALPHA, gl.UNSIGNED_BYTE, bytes);
      tileW = W; tileH = H;
    }
    buildSdf();
    mq.appendChild(c); mq.classList.add("gl");

    var dpr = 1, bw = 0, bh = 0, top = 0, mqH = 0, scroll = 0, bgDirty = true, half = document.createElement("canvas"), hx = half.getContext("2d");
    function resizeGl() {
      if (!mq.offsetHeight) return false;
      dpr = Math.min(devicePixelRatio || 1, LOW ? 1.5 : 2); mqH = mq.offsetHeight; top = mq.offsetTop - mqH / 2 - PAD;
      bw = mq.offsetWidth; bh = mqH + PAD + PADB;
      c.width = Math.round(bw * dpr); c.height = Math.round(bh * dpr);
      return true;
    }
    function render() {
      if (!mqH && !resizeGl()) return;
      if (!document.getElementById("v-home").classList.contains("active")) return;
      gl.viewport(0, 0, c.width, c.height);
      if (bgDirty) {
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tBg);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
        var sw = Math.max(1, Math.round(cv.width / 2)), shh = Math.max(1, Math.round(cv.height / 2));
        if (half.width !== sw || half.height !== shh) { half.width = sw; half.height = shh; }
        hx.clearRect(0, 0, sw, shh); hx.filter = "blur(" + (3 * cv.width / innerWidth / 2).toFixed(2) + "px)"; hx.drawImage(cv, 0, 0, sw, shh); hx.filter = "none";
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, half);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        bgDirty = false;
      }
      var base = isDark() ? [0, 0, 0] : [242 / 255, 242 / 255, 247 / 255];
      gl.uniform2f(U.uView, innerWidth, innerHeight);
      gl.uniform2f(U.uTile, tileW, tileH);
      gl.uniform4f(U.uBand, top, bh, dpr, bw);
      gl.uniform1f(U.uOff, scroll % tileW);
      gl.uniform1f(U.uSpread, SPREAD);
      gl.uniform1f(U.uFat, F / 2);
      gl.uniform1f(U.uDark, isDark() ? 1 : 0);
      gl.uniform1f(U.uPad, PAD); gl.uniform1f(U.uMqH, mqH); gl.uniform1f(U.uLow, LOW ? 1 : 0);
      gl.uniform3f(U.uBase, base[0], base[1], base[2]);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    return {
      resize: function () { if (resizeGl()) render(); },
      dirty: function () { bgDirty = true; },
      tick: function (dt) { scroll += dt * 60 * (tileH / (mqH || 1)); render(); },
      render: render
    };
  })();
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var playing = !reduce, clock = 8, last = 0, acc = 0;
  function loop(ts) {
    if (!playing) return;
    var dt = last ? Math.min(.1, (ts - last) / 1000) : 0; last = ts; acc += dt; clock += dt;
    if (acc >= 1 / 30) { acc = 0; draw(clock); }
    if (GX) GX.tick(dt);
    requestAnimationFrame(loop);
  }
  var pb = document.getElementById("pause");
  function setPlay(on) {
    playing = on; last = 0;
    pb.setAttribute("aria-pressed", String(!on));
    pb.querySelector(".m-txt").textContent = on ? "暫停背景動畫" : "播放背景動畫";
    mq.querySelectorAll("i").forEach(function (i) { i.style.animationPlayState = on ? "running" : "paused"; });
    if (on) requestAnimationFrame(loop);
  }
  pb.addEventListener("click", function () { setPlay(!playing); });

  readTokens(); resize();
  addEventListener("resize", resize);
  dark.addEventListener("change", function () { readTokens(); draw(clock); if (GX) GX.render(); });
  new MutationObserver(function () { readTokens(); draw(clock); if (GX) GX.render(); }).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
  setPlay(playing);

  (function refraction() {
    var on = !LOW && /Chrome\/\d+/.test(navigator.userAgent) && window.CSS && CSS.supports("backdrop-filter", "blur(1px) url(#a)") && !matchMedia("(prefers-reduced-transparency: reduce)").matches;
    document.documentElement.classList.add(on ? "rf" : "no-rf");
    if (!on) return;
    var NS = "http://www.w3.org/2000/svg", defs = document.createElementNS(NS, "svg"), seq = 0, queue = new Set(), raf = 0;
    defs.setAttribute("width", "0"); defs.setAttribute("height", "0"); defs.setAttribute("aria-hidden", "true");
    defs.style.position = "absolute";
    document.body.appendChild(defs);
    function map(w, h, r, bevel, done) {
      var c2 = document.createElement("canvas"); c2.width = w; c2.height = h;
      var x2 = c2.getContext("2d"), img = x2.createImageData(w, h), D = img.data, hx = w / 2, hy = h / 2, x, y;
      for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
        var px = x + .5 - hx, py = y + .5 - hy, ax = Math.abs(px), ay = Math.abs(py);
        var qx = ax - (hx - r), qy = ay - (hy - r), nx, ny, dist;
        if (qx > 0 && qy > 0) { var l = Math.hypot(qx, qy); dist = l - r; nx = qx / l; ny = qy / l; }
        else if (qx > qy) { dist = qx - r; nx = 1; ny = 0; }
        else { dist = qy - r; nx = 0; ny = 1; }
        nx *= px < 0 ? -1 : 1; ny *= py < 0 ? -1 : 1;
        var m = 1 - Math.min(1, Math.max(0, -dist / bevel)); m *= m;
        var i = (y * w + x) * 4;
        D[i] = 128 - nx * m * 127; D[i + 1] = 128 - ny * m * 127; D[i + 2] = 128; D[i + 3] = 255;
      }
      x2.putImageData(img, 0, 0);
      c2.toBlob(function (b) { if (b) done(URL.createObjectURL(b)); });
    }
    function chan(scale, keep) {
      var m = keep === "r" ? "1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0" : keep === "g" ? "0 0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1 0" : "0 0 0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0 1 0";
      return '<feDisplacementMap in="SourceGraphic" in2="m" scale="' + scale + '" xChannelSelector="R" yChannelSelector="G" result="d' + keep + '"/><feColorMatrix in="d' + keep + '" type="matrix" values="' + m + '" result="' + keep + '"/>';
    }
    function apply(el) {
      var w = Math.round(el.offsetWidth), h = Math.round(el.offsetHeight);
      if (!w || !h) return;
      var key = w + "x" + h;
      if (el.dataset.rf === key) return;
      el.dataset.rf = key;
      var cs = getComputedStyle(el), r = Math.min(parseFloat(cs.borderTopLeftRadius) || 0, w / 2, h / 2);
      var bevel = Math.max(6, Math.min(22, Math.min(w, h) / 2)), S = Math.min(36, bevel * 1.6);
      var id = el.dataset.rfid || ("rf" + (++seq)); el.dataset.rfid = id;
      map(w, h, r, bevel, function (url) {
        if (el.dataset.rf !== key) { URL.revokeObjectURL(url); return; }
        var old = document.getElementById(id);
        if (old) { URL.revokeObjectURL(old.dataset.url); old.remove(); }
        var f = document.createElementNS(NS, "filter");
        f.setAttribute("id", id); f.dataset.url = url;
        f.setAttribute("x", "0"); f.setAttribute("y", "0"); f.setAttribute("width", w); f.setAttribute("height", h);
        f.setAttribute("filterUnits", "userSpaceOnUse"); f.setAttribute("color-interpolation-filters", "sRGB");
        f.innerHTML = '<feImage href="' + url + '" x="0" y="0" width="' + w + '" height="' + h + '" preserveAspectRatio="none" result="m"/>' +
          chan(S * 1.12, "r") + chan(S, "g") + chan(S * .88, "b") +
          '<feComposite in="r" in2="g" operator="arithmetic" k2="1" k3="1" result="rg"/><feComposite in="rg" in2="b" operator="arithmetic" k2="1" k3="1"/>';
        defs.appendChild(f);
        var base = "blur(" + (el.classList.contains("strong") ? 32 : 12) + "px) saturate(140%)";
        el.style.backdropFilter = base + " url(#" + id + ")";
        if (!/url\(/.test(getComputedStyle(el).backdropFilter || "")) el.style.backdropFilter = base;
      });
    }
    var ro = new ResizeObserver(function (es) {
      es.forEach(function (e) { queue.add(e.target); });
      clearTimeout(raf); raf = setTimeout(function () { queue.forEach(apply); queue.clear(); }, 140);
    });
    document.querySelectorAll(".glass:not(.prominent):not(.strong)").forEach(function (el) { if (!el.parentElement.closest(".glass, .mat")) ro.observe(el); });
  })();
  SL.visuals = { sizeMq: sizeMq, isDark: isDark, LOW: LOW };
})();
