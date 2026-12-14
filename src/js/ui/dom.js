window.SL = window.SL || {};

SL.ui = (function () {
  var timers = [], toastT;
  var motionOK = !matchMedia("(prefers-reduced-motion: reduce)").matches;

  function $(id) { return document.getElementById(id); }

  function mk(tag, a, kids) {
    var e = document.createElement(tag);
    for (var k in a || {}) {
      var v = a[k];
      if (v == null || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k === "style") e.style.cssText = v;
      else e.setAttribute(k, v === true ? "" : v);
    }
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c); });
    return e;
  }

  function mks(tag, a, text) {
    var e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (var k in a) e.setAttribute(k, a[k]);
    if (text != null) e.textContent = text;
    return e;
  }

  function fill(el, nodes) { el.replaceChildren.apply(el, nodes.filter(function (n) { return n != null && n !== false; })); }
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function clearTimers() { timers.forEach(clearTimeout); timers = []; }

  function toast(msg) {
    var t = $("toast");
    t.textContent = msg; t.classList.add("show");
    clearTimeout(toastT); toastT = setTimeout(function () { t.classList.remove("show"); }, 4000);
  }

  function seg(el, onPick) {
    var thumb = el.querySelector(".thumb");
    function place() {
      var b = el.querySelector('[aria-pressed="true"]'); if (!b || !b.offsetWidth) return;
      var r = b.getBoundingClientRect(), o = el.getBoundingClientRect(), k = Math.abs(o.width - el.offsetWidth) < 1 ? 1 : o.width / el.offsetWidth || 1;
      thumb.style.width = r.width / k + "px"; thumb.style.transform = "translateX(" + ((r.left - o.left) / k - el.clientLeft + el.scrollLeft) + "px)";
    }
    el.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) return;
      el.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      place(); onPick(b.dataset.k);
    });
    addEventListener("resize", place);
    return place;
  }

  function p2(n) { return (n < 10 ? "0" : "") + n; }
  function day(d) { return p2(d.getMonth() + 1) + "/" + p2(d.getDate()); }
  function time(d) { return p2(d.getHours()) + ":" + p2(d.getMinutes()); }
  function full(d) { return d.getFullYear() + "/" + day(d) + " " + time(d); }

  return { $: $, mk: mk, mks: mks, fill: fill, later: later, clearTimers: clearTimers, toast: toast, seg: seg, motionOK: motionOK, fmt: { day: day, time: time, full: full } };
})();

SL.state = { photo: null, analysis: null, savedId: null, savedRecordId: null, records: null, pick: [], pendingK: null };
SL.views = {};
