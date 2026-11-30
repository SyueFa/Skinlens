(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, KN = SL.content.knowledge, KB = SL.content.accuracy, sel = 5;

  ui.fill($("kList"), KN.map(function (k, i) {
    return ui.mk("button", { class: "row", role: "listitem", "data-i": i }, [
      ui.mk("span", { class: "grow" }, [k.n + " " + k.en, ui.mk("small", { text: k.d })]),
      ui.mk("span", { class: "badge lv" + k.lv, text: KB[k.lv] }),
      ui.mk("span", { class: "chev", "aria-hidden": "true", text: "›" })
    ]);
  }));

  function show(i, anim) {
    sel = i; var k = KN[i], el = $("kDetail");
    document.querySelectorAll("#kList .row").forEach(function (r) { r.setAttribute("aria-current", String(+r.dataset.i === i)); });
    ui.fill(el, [
      ui.mk("div", { class: "hd" }, [ui.mk("h2", { text: k.n + " " + k.en }), ui.mk("span", { class: "badge lv" + k.lv, text: KB[k.lv] })]),
      ui.mk("p", { class: "sub", text: k.d }),
      ui.mk("div", { class: "tbl-wrap" }, [ui.mk("table", { class: "tbl" }, [
        ui.mk("thead", null, [ui.mk("tr", null, [ui.mk("th"), ui.mk("th", { text: "VISIA" }), ui.mk("th", { text: "SkinLens" })])]),
        ui.mk("tbody", null, ["怎麼拍", "怎麼算", "看哪裡", "怎麼比"].map(function (t, j) { return ui.mk("tr", null, [ui.mk("th", { text: t }), ui.mk("td", { text: k.r[j][0] }), ui.mk("td", { text: k.r[j][1] })]); }))
      ])]),
      ui.mk("div", { class: "note" }, [ui.mk("b", { text: "手機的限制" }), k.lim])
    ]);
    if (anim) { el.classList.remove("swap"); void el.offsetWidth; el.classList.add("swap"); }
  }
  function scrollTo() { $("kDetail").scrollIntoView({ behavior: ui.motionOK ? "smooth" : "auto", block: "start" }); }

  $("kList").addEventListener("click", function (e) {
    var r = e.target.closest(".row"); if (!r) return;
    show(+r.dataset.i, true);
    if (innerWidth < 900) scrollTo();
  });

  SL.views.knowledge = {
    enter: function () {
      if (S.pendingK !== null) { show(S.pendingK, false); S.pendingK = null; if (innerWidth < 900) ui.later(scrollTo, 350); }
      else show(sel, false);
    }
  };
})();
