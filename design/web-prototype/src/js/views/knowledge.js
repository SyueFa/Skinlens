(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, KN = SL.content.knowledge, KB = SL.content.accuracy;

  ui.fill($("kList"), KN.map(function (k, i) {
    var id = "kn-" + i;
    return ui.mk("div", { class: "qa-i", "data-i": i }, [
      ui.mk("button", { class: "qa-q", type: "button", "aria-expanded": "false", "aria-controls": id }, [
        ui.mk("span", { class: "grow" }, [k.n + " " + k.en, ui.mk("small", { text: k.d })]),
        ui.mk("span", { class: "badge lv" + k.lv, text: KB[k.lv] }),
        ui.mk("span", { class: "chev", "aria-hidden": "true", text: "›" })
      ]),
      ui.mk("div", { class: "qa-a", id: id, role: "region", "aria-label": k.n + "的量測方式" }, [ui.mk("div", null, [ui.mk("div", { class: "kn-body" }, [
        ui.mk("div", { class: "tbl-wrap" }, [ui.mk("table", { class: "tbl" }, [
          ui.mk("thead", null, [ui.mk("tr", null, [ui.mk("th"), ui.mk("th", { text: "VISIA" }), ui.mk("th", { text: "SkinLens" })])]),
          ui.mk("tbody", null, ["怎麼拍", "怎麼算", "看哪裡", "怎麼比"].map(function (t, j) { return ui.mk("tr", null, [ui.mk("th", { text: t }), ui.mk("td", { text: k.r[j][0] }), ui.mk("td", { text: k.r[j][1] })]); }))
        ])]),
        ui.mk("p", { class: "kn-v" }, [ui.mk("b", { text: "驗證結果 " }), k.v]),
        ui.mk("div", { class: "note" }, [ui.mk("b", { text: "手機的限制" }), k.lim])
      ])])])
    ]);
  }));

  $("kList").addEventListener("click", function (e) {
    var b = e.target.closest(".qa-q"); if (!b) return;
    b.setAttribute("aria-expanded", String(b.getAttribute("aria-expanded") !== "true"));
  });

  function open(i) {
    var it = $("kList").querySelector('[data-i="' + i + '"]'); if (!it) return;
    $("kList").querySelectorAll(".qa-q").forEach(function (q) { q.setAttribute("aria-expanded", String(q.parentNode === it)); });
    ui.later(function () { it.scrollIntoView({ behavior: ui.motionOK ? "smooth" : "auto", block: "start" }); it.querySelector(".qa-q").focus({ preventScroll: true }); }, 350);
  }

  SL.views.knowledge = {
    enter: function () {
      if (S.pendingK !== null) { open(S.pendingK); S.pendingK = null; }
    }
  };
})();
