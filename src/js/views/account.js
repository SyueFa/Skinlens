(function () {
  var ui = SL.ui, $ = ui.$, S = SL.state, auth = SL.api.auth, mode = "login";
  S.user = null;

  function paint(el, u) {
    var g = ui.mks("svg", { viewBox: "0 0 24 24", width: "22", height: "22", fill: "none", stroke: "currentColor", "stroke-width": "1.8", "stroke-linecap": "round" });
    g.appendChild(ui.mks("path", { d: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 20a7.5 7.5 0 0 1 15 0" }));
    ui.fill(el, u && u.avatar ? [ui.mk("img", { src: u.avatar, alt: "" })] : u ? [(u.name || u.email).slice(0, 1).toUpperCase()] : [g]);
    el.classList.toggle("has", !!(u && u.avatar));
  }

  function sync() {
    var b = $("acctBtn"), u = S.user;
    b.hidden = !auth;
    if (!auth) return;
    b.href = u ? "#account" : "#login";
    b.classList.toggle("in", !!u);
    $("acctName").textContent = u ? u.name : "登入";
    b.setAttribute("aria-label", u ? "帳號設定：" + u.name : "登入");
    paint($("acctAv"), u);
  }

  function setUser(raw) {
    var prev = S.user && S.user.id;
    S.user = SL.contract.user(raw);
    if ((S.user && S.user.id) !== prev) {
      S.savedId = null; S.savedRecordId = null; S.pick = [];
      if (prev) { if (SL.agent) SL.agent.reset(); if (S.photo && S.photo.url) URL.revokeObjectURL(S.photo.url); S.analysis = null; S.photo = null; if (SL.api.reset) SL.api.reset(); }
      SL.views.history.invalidate();
    }
    sync();
    if (SL.views.report.sync) SL.views.report.sync();
    return S.user;
  }

  function busy(btn) { return btn.getAttribute("aria-disabled") === "true"; }
  function lock(btn, on, text) {
    if (on) { btn.dataset.t = btn.textContent; btn.setAttribute("aria-disabled", "true"); btn.textContent = text; }
    else { btn.removeAttribute("aria-disabled"); btn.textContent = btn.dataset.t; }
  }

  function setMode(k) {
    mode = k;
    var reg = k === "register";
    $("fldName").hidden = !reg;
    $("authTitle").textContent = reg ? "建立帳號" : "登入 SkinLens";
    $("authSubmit").textContent = reg ? "註冊並登入" : "登入";
    $("aPw").setAttribute("autocomplete", reg ? "new-password" : "current-password");
    $("aErr").hidden = true;
  }
  var placeSeg = ui.seg($("authSeg"), setMode);

  $("authForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var mail = $("aMail"), pw = $("aPw"), err = $("aErr"), btn = $("authSubmit"), reg = mode === "register";
    if (busy(btn)) return;
    var bad = !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail.value.trim()) ? [mail, "Email 格式不正確"] : pw.value.length < 8 ? [pw, "密碼至少 8 個字元"] : null;
    mail.setAttribute("aria-invalid", String(!!bad && bad[0] === mail));
    pw.setAttribute("aria-invalid", String(!!bad && bad[0] === pw));
    if (bad) { err.textContent = bad[1]; err.hidden = false; bad[0].focus(); return; }
    err.hidden = true;
    lock(btn, true, reg ? "建立中…" : "登入中…");
    var p = reg ? auth.register(mail.value.trim(), pw.value, $("aName").value.trim()) : auth.login(mail.value.trim(), pw.value);
    p.then(function (u) {
      setUser(u);
      pw.value = "";
      ui.toast(reg ? "帳號已建立" : "歡迎回來，" + S.user.name);
      var next = S.after || "#home"; S.after = null;
      location.hash = next;
    }, function (x) { err.textContent = x.message || "沒有成功，請再試一次"; err.hidden = false; })
      .then(function () { lock(btn, false); btn.textContent = mode === "register" ? "註冊並登入" : "登入"; });
  });

  function fillAccount() {
    var u = S.user;
    if (!u) return;
    $("accIdBox").hidden = $("accPwBox").hidden = !u.editable;
    $("accLimited").hidden = u.editable;
    $("accMail2").textContent = u.email;
    paint($("accAv"), u);
    $("avDel").hidden = !u.avatar;
    $("accName").value = u.name;
    $("accMail").textContent = u.email;
    $("pAge").value = u.profile.age == null ? "" : u.profile.age;
    $("pGender").value = u.profile.gender;
    $("pSkin").value = u.profile.skinType;
  }

  function save(btn, p, msg) {
    if (busy(btn)) return;
    lock(btn, true, "儲存中…");
    p().then(function (u) { if (u) { setUser(u); fillAccount(); } ui.toast(msg); }, function (x) { if (x.status !== 401) ui.toast(x.message || "沒有儲存成功，請再試一次"); })
      .then(function () { lock(btn, false); });
  }

  $("avPick").addEventListener("click", function () { $("avFile").click(); });
  $("avFile").addEventListener("change", function () {
    var f = this.files[0]; this.value = "";
    if (!f) return;
    if (f.size > 8 * 1024 * 1024) { ui.toast("照片太大了，請選 8 MB 以下的照片"); return; }
    save($("avPick"), function () { return auth.uploadAvatar(f); }, "頭像已更新");
  });
  $("avDel").addEventListener("click", function () {
    var btn = this;
    SL.dialogs.ask("移除頭像？", "會改回用名稱的第一個字顯示。", "移除", function () { save(btn, auth.deleteAvatar, "頭像已移除"); });
  });

  $("nameForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var n = $("accName"), v = n.value.trim(), ok = v.length >= 1 && v.length <= 30;
    $("eName").hidden = ok; n.setAttribute("aria-invalid", String(!ok));
    if (!ok) { n.focus(); return; }
    save(this.querySelector("[type=submit]"), function () { return auth.updateProfile({ name: v }); }, "名稱已更新");
  });

  $("profForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var a = $("pAge"), v = a.value.trim(), ok = v === "" || (/^\d+$/.test(v) && +v >= 10 && +v <= 99);
    $("eAge").hidden = ok; a.setAttribute("aria-invalid", String(!ok));
    if (!ok) { a.focus(); return; }
    var d = { age: v === "" ? null : +v, gender: $("pGender").value, skin_type: $("pSkin").value };
    save(this.querySelector("[type=submit]"), function () { return auth.updateProfile(d); }, "基本資料已更新");
  });

  $("pwForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var cur = $("pwCur"), nw = $("pwNew");
    if (!cur.value) { cur.focus(); ui.toast("請輸入目前的密碼"); return; }
    if (nw.value.length < 8) { nw.focus(); ui.toast("新密碼至少 8 個字元"); return; }
    var form = this;
    save(form.querySelector("[type=submit]"), function () { return auth.changePassword(cur.value, nw.value).then(function () { form.reset(); return null; }); }, "密碼已更新");
  });

  $("logoutBtn").addEventListener("click", function () {
    var btn = this;
    if (busy(btn)) return;
    lock(btn, true, "登出中…");
    auth.logout().then(function () { setUser(null); ui.toast("已登出"); location.hash = "#home"; }, function (x) { if (x.status === 401) { setUser(null); location.hash = "#home"; } else ui.toast(x.message || "沒有登出成功，請再試一次"); })
      .then(function () { lock(btn, false); });
  });

  // 刪除我的所有資料 (後端：DELETE /api/auth/data)；不支援的後端就不顯示
  $("accDataBox").hidden = !(auth && auth.deleteData);
  $("dataDelBtn").addEventListener("click", function () {
    var btn = this;
    if (busy(btn) || !auth.deleteData) return;
    SL.dialogs.ask("刪除我的所有資料？", "全部分析紀錄、紀錄的照片與頭像都會刪除，無法復原。帳號會保留。", "全部刪除", function () {
      lock(btn, true, "刪除中…");
      auth.deleteData().then(function (r) {
        S.savedId = null; S.savedRecordId = null; S.pick = [];
        SL.views.history.invalidate();
        setUser(r.user);
        fillAccount();
        ui.toast(r.deleted ? "已刪除 " + r.deleted + " 筆紀錄與照片" : "已刪除你的資料");
      }, function (x) { if (x.status !== 401) ui.toast(x.message || "沒有刪除成功，請再試一次"); })
        .then(function () { lock(btn, false); });
    });
  });

  function expired() {
    if (!S.user) return;
    setUser(null);
    ui.toast("登入已過期，請重新登入");
    if ($("v-account").classList.contains("active")) { S.after = "#account"; location.replace("#login"); }
  }
  SL.api.onUnauthorized = expired;

  SL.account = {
    supported: !!auth,
    refresh: function () { return auth.me().then(setUser); },
    ready: auth ? auth.me().then(setUser).catch(function () { return setUser(null); }) : Promise.resolve(null),
    sync: sync
  };

  SL.views.login = {
    enter: function () {
      if (S.user) { location.replace("#account"); return; }
      $("authDemo").hidden = !SL.api.capabilities.demo;
      $("authLead").textContent = S.after === "#capture" ? "登入後再分析一次，分析完按「存到我的紀錄」就能保存結果。" : "登入後，分析完按「存到我的紀錄」就能保存結果、追蹤變化；沒按就不留下任何資料。";
      setMode(mode);
      requestAnimationFrame(placeSeg);
    }
  };
  SL.views.account = {
    enter: function () {
      if (!S.user) { S.after = "#account"; location.replace("#login"); return; }
      fillAccount();
    }
  };
  sync();
})();
