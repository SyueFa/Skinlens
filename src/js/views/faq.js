(function () {
  var ui = SL.ui, $ = ui.$, sending = false, topicEdited = false;

  ui.fill($("qa"), SL.content.faq.map(function (q, i) {
    return ui.mk("div", { class: "qa-i" }, [
      ui.mk("button", { class: "qa-q", "aria-expanded": String(i === 0), "aria-controls": "qa" + i }, [ui.mk("span", { class: "grow", text: q[0] }), ui.mk("span", { class: "chev", "aria-hidden": "true", text: "›" })]),
      ui.mk("div", { class: "qa-a", id: "qa" + i, role: "region" }, [ui.mk("div", null, [ui.mk("p", { text: q[1] })])])
    ]);
  }));
  $("qa").addEventListener("click", function (e) { var b = e.target.closest(".qa-q"); if (b) b.setAttribute("aria-expanded", String(b.getAttribute("aria-expanded") !== "true")); });

  $("form").addEventListener("submit", function (e) {
    e.preventDefault();
    if (sending) return;
    var form = this, mail = $("fMail"), msg = $("fMsg"), btn = form.querySelector("[type=submit]");
    var okMail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail.value.trim()), okMsg = msg.value.trim().length > 0;
    $("eMail").hidden = okMail; $("eMsg").hidden = okMsg;
    mail.setAttribute("aria-invalid", String(!okMail)); msg.setAttribute("aria-invalid", String(!okMsg));
    if (!okMail) { mail.focus(); return; }
    if (!okMsg) { msg.focus(); return; }
    sending = true; btn.setAttribute("aria-disabled", "true"); btn.textContent = "送出中…";
    SL.api.sendContact({ name: $("fName").value.trim(), email: mail.value.trim(), topic: $("fTopic").value, message: msg.value.trim() }).then(function (res) {
      ui.toast(res.delivered ? "已送出，我們會用 Email 回覆你" : "這是示範頁面，訊息不會寄出");
      form.reset();
    }, function (err) { if (err.status !== 401) ui.toast(err.message || "沒有送出成功，請再試一次"); })
      .then(function () { sending = false; btn.removeAttribute("aria-disabled"); btn.textContent = "送出"; });
  });

  if (SL.api.capabilities.contact === false) {
    $("form").hidden = true;
    $("contactLead").textContent = "目前請直接寫信給我們：";
  }

  $("fTopic").addEventListener("change", function () { topicEdited = true; });
  $("form").addEventListener("reset", function () { topicEdited = false; });

  function fill(topic, message) {
    function apply() {
      if (location.hash !== "#contact" || SL.api.capabilities.contact === false || sending) return;
      var field = $("fTopic"), msg = $("fMsg");
      var next = Array.from(field.options).some(function (option) { return option.value === topic; }) ? topic : "其他";
      function setDraft() {
        if (location.hash !== "#contact" || SL.api.capabilities.contact === false || sending) return;
        field.value = next;
        topicEdited = true;
        msg.value = message;
        $("eMsg").hidden = true;
        msg.removeAttribute("aria-invalid");
        $("fMail").focus();
      }
      if ((msg.value && msg.value !== message) || ((topicEdited || field.selectedIndex > 0) && field.value !== next)) {
        msg.focus({ preventScroll: true });
        SL.dialogs.ask("取代聯絡表單內容？", "要用小幫手的草稿取代目前的主題和內容嗎？", "取代", setDraft);
      } else setDraft();
    }
    if (location.hash === "#contact") apply();
    else {
      // 等 app.js 切到聯絡頁，避免換頁時關掉確認視窗或移走焦點。
      addEventListener("hashchange", apply, { once: true });
      location.hash = "#contact";
    }
  }

  SL.views.faq = { fill: fill };
})();
