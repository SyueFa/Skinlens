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
    var sh = d ? ".36" : ".17", rimT = d ? ".54" : ".77", rimB = d ? ".38" : ".62";
    var mid = d ? ".06" : ".10", ol = d ? ".32" : ".24", sp = d ? ".61" : ".9", R = F / 2;
    return svg('<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="' + rimT + '"/><stop offset=".22" stop-color="#fff" stop-opacity="' + mid + '"/><stop offset=".78" stop-color="#fff" stop-opacity="' + mid + '"/><stop offset="1" stop-color="#fff" stop-opacity="' + rimB + '"/></linearGradient>' +
      '<filter id="s" x="-10%" y="-40%" width="120%" height="180%">' + (R > 0 ? '<feMorphology operator="dilate" radius="' + R + '"/>' : '') + '<feGaussianBlur stdDeviation="6"/></filter>' +
      dil("f", R) + ring("o", R + 1.6, R, "#123577", ol) + ring("w", R, R - 1.7, "#fff", sp) + '</defs>' +
      T + ' fill="#000" fill-opacity="' + sh + '" filter="url(#s)" transform="translate(0 5)">' + TEXT + "</text>" +
      T + ' fill="url(#g)" filter="url(#f)">' + TEXT + "</text>" +
      T + ' fill="#000" filter="url(#o)">' + TEXT + "</text>" +
      T + ' fill="#000" filter="url(#w)">' + TEXT + "</text>");
  }
  var mq = document.getElementById("mq");
  function buildMq() {
    F = innerWidth >= 900 ? 4 : 0;
    mq.style.setProperty("--m", svg('<defs>' + dil("f", F / 2) + '</defs>' + T + ' fill="#000" filter="url(#f)">' + TEXT + "</text>"));
    mq.style.setProperty("--e", edge(isDark()));
  }
  function placeMq() {
    var home = document.getElementById("v-home"), copy = home.querySelector(".copy");
    if (!copy.offsetHeight) return;
    var top = document.querySelector(".head").getBoundingClientRect().bottom;
    var bottom = parseFloat(getComputedStyle(copy).bottom) + copy.offsetHeight;
    // 字級放大或矮螢幕時允許首頁向下捲動，讓字帶上下都保有間距。
    home.style.minHeight = Math.max(560, Math.ceil(top + bottom + 108)) + "px";
    var room = copy.offsetTop - top;
    mq.style.height = Math.round(Math.min(Math.max(110, Math.min(280, innerWidth * .18)), room - 32)) + "px";
    mq.style.top = Math.round(top + room * .5) + "px";
  }
  function sizeMq() {
    if (!mq.offsetHeight) return;
    placeMq();
    var tw = W * mq.clientHeight / H;
    mq.style.setProperty("--tw", -tw + "px");
    mq.style.setProperty("--dur", tw / 60 + "s");
    if (GX) GX.resize();
  }

  var cv = document.getElementById("field"), ctx = cv.getContext("2d"), w, h, dpr;
  var LOW = matchMedia("(pointer: coarse)").matches || innerWidth < 900;
  // 兩組曲線共用相同節點。依畫面比例插值，讓直式和橫式都有留白與交疊。
  var bands = [
    [[-.08,.14, .21,.17, .20,.33, .48,.40, .76,.47, .79,.70, 1.1,.63],
     [-.08,.08, .15,.12, .13,.32, .38,.43, .64,.54, .62,.76, 1.1,.66]],
    [[.10,-.10, .12,.08, .40,.085, .36,.34, .33,.53, .56,.49, .65,.70, .74,.91, .95,.78, 1.1,.94],
     [.06,-.10, .10,.12, .27,.03, .29,.34, .31,.56, .44,.54, .51,.72, .60,.95, .93,.75, 1.1,1.03]],
    [[.58,-.1, .84,.04, .69,.32, 1.10,.42],
     [.59,-.1, .81,.03, .69,.37, 1.10,.46]],
    [[-.05,1.12, .03,.90, .27,.81, .47,.79, .74,.76, .79,.99, 1.03,1.12],
     [.11,1.12, .18,.89, .44,.73, .605,.73, .78,.73, .74,.98, .92,1.12]],
    [[-.19,1.12, -.08,.90, .11,.87, .32,.86, .50,.85, .62,.99, .72,1.12],
     [.03,1.12, .11,.89, .26,.81, .45,.81, .61,.81, .64,.96, .76,1.12]]
  ];
  var curves, ink, night;
  function palette() {
    night = isDark();
    var wide = Math.min(1, Math.max(0, (w / h - .5) / 1.1));
    curves = bands.map(function (pair) {
      return pair[0].map(function (v, i) { return (v + (pair[1][i] - v) * wide) * (i % 2 ? h : w); });
    });
    function wash(x, y, u, v, l, d) {
      var g = ctx.createLinearGradient(w * x, h * y, w * u, h * v);
      var stops = night ? d : l;
      stops.forEach(function (s, i) { g.addColorStop(i / (stops.length - 1), s); });
      return g;
    }
    function glow(x, y, r, l, d) {
      var g = ctx.createRadialGradient(w*x, h*y, 0, w*x, h*y, r * Math.min(w, h));
      g.addColorStop(0, night ? d : l); g.addColorStop(1, "transparent");
      return g;
    }
    ink = {
      crestLight: wash(.18,.10,.48,.83, ["#9dd6ff","#bbf6ff","#c4fcff"], ["#6878ff","#88e3ff","#5ed8ff"]),
      poolLight: glow(.55,.85,.30,"#72f8ed65","#42ffdc58"),
      paper: wash(.12,.28,.4,.88, ["#e6e8e9","#f1f3f4"], ["#030715","#000104"]),
      mint: wash(.14,-.05,.02,.31, ["#209d9c","#59c4b7","#aaf1d7"], ["#04122d","#062052","#153689"]),
      sky: wash(.91,.28,.51,.73, ["#093bc4","#3378f7","#9de8ff"], ["#141779","#1c42b8","#4ab6ff"]),
      blue: wash(.70,-.05,.37,.56, ["#021945","#00287b","#043bc4","#2f64f6"], ["#03041b","#090945","#0e1492","#313be2"]),
      depth: wash(.94,.02,.83,.42, ["#020a2f","#04236e"], ["#010318","#070946"]),
      jade: wash(.60,.72,.47,1.04, ["#6be6b9","#25c994","#019075"], ["#58e89e","#088364","#02403d"]),
      aqua: wash(.74,.68,.67,.94, ["#029cc5","#0fc5b8"], ["#22d9eb","#41efba"]),
      ice: wash(.24,.78,.38,1.02, ["#5fcff8","#038eda"], ["#054ae3","#03246d"]),
      pool: wash(.52,.80,.55,1.03, ["#03b6bb","#0079bb","#0452a8"], ["#07edf3","#0085c7","#07339a"])
    };
  }

  // 每個錨點和相鄰控制點一起移動，維持切線連續，不在浪緣產生尖角。
  function wave(index, t) {
    var q = curves[index], path = new Path2D(), dx = 0, dy = 0;
    var ax = Math.min(22, w * .022), ay = Math.min(19, h * .021);
    for (var i = 0; i < q.length; i += 6) {
      var f = t * .22 + index * 1.75 + i * .22;
      var x = ax * (.76 * Math.sin(f) + .24 * Math.cos(f * 1.65));
      var y = ay * (.72 * Math.cos(f * .89) + .28 * Math.sin(f * 1.51));
      if (!i) path.moveTo(q[0] + x, q[1] + y);
      else path.bezierCurveTo(q[i-4] + dx, q[i-3] + dy, q[i-2] + x, q[i-1] + y, q[i] + x, q[i+1] + y);
      dx = x; dy = y;
    }
    if (index < 3) {
      path.lineTo(w * 1.12, -h * .15);
      path.lineTo(q[0], -h * .15);
    }
    path.closePath();
    return path;
  }

  // 細微顆粒固定在畫面上，只建一次，避免漸層色帶與逐幀噪點。
  function grain() {
    var tile = document.createElement("canvas"), seed = 113;
    tile.width = tile.height = 128;
    var c = tile.getContext("2d"), data = c.createImageData(128, 128);
    for (var i = 0; i < data.data.length; i += 4) {
      seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
      data.data[i] = data.data[i+1] = data.data[i+2] = seed >>> 24;
      data.data[i+3] = 255;
    }
    c.putImageData(data, 0, 0);
    root.style.setProperty("--field-grain", 'url("' + tile.toDataURL() + '")');
  }
  // 在小畫布做內緣光暈，沿用同一條曲線裁切，避免全畫面模糊。
  var halo = document.createElement("canvas"), soft = halo.getContext("2d");
  function edgeLight(shape, tint) {
    var sx = halo.width / w, sy = halo.height / h;
    soft.setTransform(sx, 0, 0, sy, 0, 0);
    soft.clearRect(0, 0, w, h);
    soft.strokeStyle = tint;
    var radius = Math.min(w, h) * .17;
    for (var i = 1; i <= 10; i++) {
      soft.globalAlpha = .066 - i * .006;
      soft.lineWidth = radius * i / 10;
      soft.stroke(shape);
    }
    ctx.save(); ctx.clip(shape);
    ctx.drawImage(halo, 0, 0, w, h);
    ctx.restore();
  }
  function readTokens() {
    buildMq();
    if (w && h) palette();
  }
  function draw(t) {
    if (GX) GX.dirty();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var top = wave(0,t), veil = wave(1,t), crest = wave(3,t), foot = wave(4,t);
    function paint(shape, tint) { ctx.fillStyle = tint; ctx.fill(shape); }
    function inside(shape, mask, tint) {
      ctx.save(); ctx.clip(mask); paint(shape, tint); ctx.restore();
    }
    ctx.fillStyle = ink.paper; ctx.fillRect(0, 0, w, h);
    paint(top, ink.mint);
    paint(veil, ink.sky);
    inside(top, veil, ink.blue);
    edgeLight(veil, ink.crestLight);
    inside(wave(2,t), top, ink.depth);
    paint(crest, ink.jade);
    inside(crest, veil, ink.aqua);
    paint(foot, ink.ice);
    inside(foot, crest, ink.pool);
    paint(crest, ink.poolLight);
  }
  function resize() {
    w = innerWidth; h = innerHeight;
    dpr = Math.min(devicePixelRatio || 1, LOW ? 1.25 : 1.5);
    halo.width = Math.ceil(w / 7); halo.height = Math.ceil(h / 7);
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    if ((innerWidth >= 900 ? 4 : 0) !== F) buildMq();
    palette(); draw(clock); sizeMq();
  }

  // 沿用首頁的距離場，折射只沿筆畫的弧面變化，中央保留背景顏色。
  var opaque = matchMedia("(prefers-reduced-transparency: reduce)");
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
      " float bevel=clamp(uMqH*.048,3.5,14.);",
      " if(d>bevel*2.1){gl_FragColor=vec4(0.);return;}",
      " float ds=sd(t-vec2(0.,bevel*.45*k))/k;",
      " float sh=(1.-smoothstep(-.32,1.55,ds/bevel))*(uDark>.5?.30:.16);",
      " float aa=.78/uBand.z;",
      " float a=1.-smoothstep(-aa,aa,d);",
      " if(a<=0.){gl_FragColor=vec4(vec3(.012,.048,.11)*sh,sh);return;}",
      " vec2 e=vec2(max(1.15,bevel*.24)*k,0.);",
      " vec2 n=normalize(vec2(sd(t+e)-sd(t-e),sd(t+e.yx)-sd(t-e.yx))+1e-5);",
      " float edge=1.-smoothstep(0.,bevel,-d);",
      " float bend=edge*bevel*1.36;",
      " vec2 page=css;",
      " vec2 sampleAt=page-n*bend+vec2(0.,.15*bevel);",
      " vec3 col=bg(sampleAt);",
      " if(uLow<.5){vec2 ca=n*edge*.62; col.r=bg(sampleAt+ca).r;col.b=bg(sampleAt-ca).b;}",
      " float luma=dot(col,vec3(.213,.715,.072));",
      " float light=dot(n,vec2(-.60,-.80));",
      " float key=pow(max(light,0.),3.), bounce=pow(max(-light,0.),4.);",
      " float face=t.y/uTile.y;",
      " float sheen=.09+.16*(1.-smoothstep(.15,.44,face))+.09*smoothstep(.62,.84,face);",
      " col=mix(col,vec3(.85,.94,1.),sheen*(1.-luma*.7));",
      " col*=1.-(.13+.15*luma)*edge*(1.-key*.75);",
      " float gleam=.5+.5*cos(12.*css.x/uMqH+face*5.);",
      " col+=vec3(.84,.94,1.)*(key*.45+bounce*.24+.09*gleam)*edge*edge;",
      " float rim=1.-smoothstep(.34,1.15+aa,-d);",
      " col=mix(col,vec3(.98,1.,1.),rim*(.38+.48*key+.31*bounce+.13*gleam));",
      " float border=1.-smoothstep(0.,1.+aa,abs(d));",
      " col=mix(col,vec3(.016,.082,.19),border*.39*luma);",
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
    c.addEventListener("webglcontextlost", function () {
      mq.classList.remove("gl"); c.remove(); GX = null;
    });

    var dpr = 1, bw = 0, bh = 0, top = 0, mqH = 0, scroll = 0, bgDirty = true, half = document.createElement("canvas"), hx = half.getContext("2d");
    function resizeGl() {
      if (!mq.offsetHeight) return false;
      dpr = Math.min(devicePixelRatio || 1, LOW ? 1.5 : 2); mqH = mq.offsetHeight; top = mq.offsetTop - mqH / 2 - PAD;
      bw = mq.offsetWidth; bh = mqH + PAD + PADB;
      bgDirty = true;
      c.width = Math.round(bw * dpr); c.height = Math.round(bh * dpr);
      return true;
    }
    function render() {
      if (opaque.matches || (!mqH && !resizeGl())) return;
      if (!document.getElementById("v-home").classList.contains("active")) return;
      gl.viewport(0, 0, c.width, c.height);
      if (bgDirty) {
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tBg);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
        // 只上傳字帶與上下留白，保留筆畫邊緣折射所需的取樣空間。
        var scale = cv.height / h;
        var sw = Math.max(1, Math.round(cv.width / 2)), shh = Math.max(1, Math.round(bh * scale / 2));
        if (half.width !== sw || half.height !== shh) { half.width = sw; half.height = shh; }
        hx.clearRect(0, 0, sw, shh);
        hx.filter = "blur(" + (1.2 * scale).toFixed(2) + "px)";
        hx.drawImage(cv, 0, top * scale, cv.width, bh * scale, 0, 0, sw, shh);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, half);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        bgDirty = false;
      }
      var base = isDark() ? [0, 0, 0] : [242 / 255, 242 / 255, 247 / 255];
      gl.uniform2f(U.uView, bw, bh);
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
  var motion = matchMedia("(prefers-reduced-motion: reduce)"), userPaused = false;
  var playing = !motion.matches, clock = 8, last = 0, acc = 0, frame = 0;
  var pb = document.getElementById("pause");
  function loop(ts) {
    var dt = last ? Math.min(.1, (ts - last) / 1000) : 0;
    last = ts; acc += dt;
    var home = !document.body.classList.contains("inner"), interval = home ? 1 / 24 : 1 / 10;
    if (acc >= interval) {
      // 改色或調整尺寸時重現最後繪製的相位，暫停的背景不跳動。
      clock += acc - acc % interval;
      acc %= interval;
      draw(clock);
    }
    if (home && GX) GX.tick(dt);
    frame = requestAnimationFrame(loop);
  }
  function syncMotion() {
    cancelAnimationFrame(frame);
    last = 0;
    var run = playing && !document.hidden;
    mq.querySelectorAll("i").forEach(function (i) { i.style.animationPlayState = run ? "running" : "paused"; });
    if (run) frame = requestAnimationFrame(loop);
  }
  function setPlay(on) {
    playing = on;
    pb.setAttribute("aria-pressed", String(!on));
    pb.querySelector(".m-txt").textContent = on ? "暫停背景動畫" : "播放背景動畫";
    syncMotion();
  }
  pb.addEventListener("click", function () { userPaused = playing; setPlay(!playing); });
  opaque.addEventListener("change", function () { if (GX) GX.resize(); });
  motion.addEventListener("change", function () { setPlay(!motion.matches && !userPaused); });
  document.addEventListener("visibilitychange", syncMotion);

  grain(); readTokens(); resize();
  addEventListener("resize", resize);
  if (window.ResizeObserver) {
    var layout = new ResizeObserver(sizeMq);
    layout.observe(document.querySelector("#v-home .copy"));
    layout.observe(document.querySelector(".head"));
  }
  dark.addEventListener("change", function () { readTokens(); draw(clock); if (GX) GX.render(); });
  new MutationObserver(function () { readTokens(); draw(clock); if (GX) GX.render(); }).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
  setPlay(playing);

  (function refraction() {
    var on = !LOW && /Chrome\/\d+/.test(navigator.userAgent) && window.CSS && CSS.supports("backdrop-filter", "blur(1px) url(#a)") && !opaque.matches;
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
      var bevel = Math.max(6, Math.min(16, Math.min(w, h) * .24)), S = Math.min(26, bevel * 1.75);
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
          chan(S * 1.06, "r") + chan(S, "g") + chan(S * .94, "b") +
          '<feComposite in="r" in2="g" operator="arithmetic" k2="1" k3="1" result="rg"/><feComposite in="rg" in2="b" operator="arithmetic" k2="1" k3="1"/>';
        defs.appendChild(f);
        var base = "blur(10px) saturate(132%)";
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
