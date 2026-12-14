SL.advice = (function () {
  var ui = SL.ui, C = SL.content, KEYS = SL.contract.KEYS;

  function meta(k, d) {
    var a = d.absolute, out = [];
    if (d.count != null && d.countName) out.push(d.countName + " " + d.count + (k === "wrinkles" ? " 條" : " 個"));
    if (a) out.push(a.name + " " + a.value + (a.unit === "%" ? "%" : " " + a.unit));
    return out.join(" · ");
  }

  function render(el, ind, extra, prio, id, opt) {
    extra = extra || {}; opt = opt || {};
    var ref = function (k) { return C.knowledge[KEYS.indexOf(k)].lv === 3 ? 1 : 0; };
    var pri = prio && prio.length ? prio : KEYS.filter(function (k) { return ind[k].level >= 2; })
      .sort(function (a, b) { return ref(a) - ref(b) || ind[a].score - ind[b].score; }).slice(0, 3).map(function (k) { return { key: k, why: "" }; });
    var pk = pri.map(function (p) { return p.key; });
    var name = function (k) { return C.indicators[KEYS.indexOf(k)].name; };

    ui.fill(el, [
      ui.mk("p", { class: "sub adv-lead", text: pk.length ? "優先改善：" + pk.map(name).join("、") + "。點各項看保養建議。" : "各項都在輕微以下，維持基本保養即可。點各項看保養建議。" }),
      ui.mk("div", { class: "adv ind" }, KEYS.map(function (k, i) {
        var d = ind[k], x = extra[k] || {}, rid = id + "-adv-" + i, s = Math.round(d.score), m = meta(k, d);
        var tips = x.tips && x.tips.length ? x.tips : C.advice[k][d.level];
        var doctor = x.doctor || (d.level >= 3 ? C.doctor[k] || "" : "");
        var body = [
          (x.personal || []).length ? ui.mk("ul", { class: "adv-list" }, x.personal.map(function (p) { return ui.mk("li", null, [ui.mk("b", { text: p[0] }), p[1]]); })) : null,
          ui.mk("ul", { class: "adv-list" }, tips.map(function (t) { return ui.mk("li", { text: t }); })),
          doctor ? ui.mk("p", { class: "adv-doc", text: doctor }) : null,
          opt.link ? ui.mk("a", { class: "adv-kn", href: "#knowledge", "data-k": i, text: (k === "pores" ? "手機照片分數常偏低，" : "") + "怎麼量、準不準 →" }) : null
        ];
        return ui.mk("div", { class: "qa-i" }, [
          ui.mk("button", { class: "qa-q", type: "button", "aria-expanded": String(pk.indexOf(k) > -1), "aria-controls": rid, "aria-label": name(k) + " " + s + " 分，" + C.levels[d.level] + (m ? "，" + m : "") + "，保養建議" }, [
            ui.mk("span", { class: "ind-n", text: name(k) }),
            ui.mk("span", { class: "dt-bar", "aria-hidden": "true" }, [ui.mk("i", { "data-w": d.score, style: "width:" + (opt.anim ? 0 : d.score) + "%;background:var(--l" + d.level + ")" })]),
            ui.mk("span", { class: "dt-v num", text: s }),
            ui.mk("span", { class: "badge lv" + d.level, text: C.levels[d.level] }),
            ui.mk("span", { class: "chev", "aria-hidden": "true", text: "›" }),
            m ? ui.mk("span", { class: "ind-m", text: m }) : null
          ]),
          ui.mk("div", { class: "qa-a", id: rid, role: "region", "aria-label": name(k) + "的保養建議" }, [ui.mk("div", null, body)])
        ]);
      })),
      ui.mk("p", { class: "sub adv-foot", text: "建議僅供保養參考，不是醫療診斷。" })
    ]);
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest(".adv .qa-q");
    if (b) { b.setAttribute("aria-expanded", String(b.getAttribute("aria-expanded") !== "true")); return; }
    var a = e.target.closest(".adv-kn");
    if (a) { e.preventDefault(); SL.dialogs.dismissAll(); SL.state.pendingK = +a.dataset.k; location.hash = "#knowledge"; }
  });

  return { render: render };
})();
