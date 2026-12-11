/* مدیریت الگوی فرم: سؤال‌ها، وضعیت‌های تماس و فهرست‌های فرم مورد حاد
   نسخهٔ 1.17.0: بدون async/await — سازگار با مرورگرهای قدیمی رایانه‌های اداری */
(function () {
  "use strict";
  var API = window.S.api;
  var $ = function (id) { return document.getElementById(id); };
  /* فرم فعلی — الگو به تفکیک فرم مدیریت می‌شود */
  var currentForm = (window.__FORM_KEY__ || "tel");
  var currentKind = "survey";

  function formMeta(key) {
    var forms = window.__FORMS__ || [];
    for (var i = 0; i < forms.length; i++) if (forms[i].key === key) return forms[i];
    return null;
  }

  function miniBtns(kind, item) {
    return '<div class="mini">' +
      '<button class="iconbtn" data-up="' + kind + ':' + item.id + '" title="بالا">↑</button>' +
      '<button class="iconbtn" data-down="' + kind + ':' + item.id + '" title="پایین">↓</button>' +
      '<button class="iconbtn" data-edit="' + kind + ':' + item.id + '" title="ویرایش متن">✏</button>' +
      '<button class="iconbtn" data-toggle="' + kind + ':' + item.id + '" title="' +
      (item.is_active ? "غیرفعال‌سازی" : "فعال‌سازی") + '">' + (item.is_active ? "◉" : "○") + '</button>' +
      '<button class="iconbtn danger" data-del="' + kind + ':' + item.id + '" title="حذف کامل">🗑</button>' +
      '</div>';
  }

  function renderQuestions(rows) {
    var box = $("qList");
    if (!rows.length) { box.innerHTML = '<span class="muted">سؤالی ثبت نشده است.</span>'; return; }
    box.innerHTML = rows.map(function (q) {
      return '<div class="tmrow' + (q.is_active ? "" : " inactive") + '" data-kind="q" data-id="' + q.id + '">' +
        '<span class="txt">' + q.text + '</span>' +
        miniBtns("q", q) +
        '</div>';
    }).join("");
  }

  function renderContacts(rows) {
    var box = $("cList");
    if (!rows.length) { box.innerHTML = '<span class="muted">وضعیتی ثبت نشده است.</span>'; return; }
    box.innerHTML = rows.map(function (c) {
      return '<div class="tmrow' + (c.is_active ? "" : " inactive") + '" data-kind="c" data-id="' + c.id + '">' +
        '<span class="txt">' + c.text +
        '<br><span class="muted" style="font-size:11.5px">' +
        (c.requires_answers ? "نیازمند تکمیل جدول نظرسنجی" : "بدون نیاز به تکمیل جدول") +
        '</span></span>' +
        '<label class="switchline"><input type="checkbox" data-requires="' + c.id + '"' +
        (c.requires_answers ? " checked" : "") + '> نیازمند تکمیل جدول</label>' +
        miniBtns("c", c) +
        '</div>';
    }).join("");
  }

  function reload() {
    if (currentKind === "case") return reloadAcute();
    return window.S.fetchJSON(API("/template/questions?form=" + encodeURIComponent(currentForm))).then(function (qs) {
      return window.S.fetchJSON(API("/template/contact-options?form=" + encodeURIComponent(currentForm))).then(function (cs) {
        renderQuestions(qs);
        renderContacts(cs);
      });
    });
  }

  function setForm(key) {
    currentForm = key;
    var meta = formMeta(key);
    currentKind = (meta && meta.kind === "case") ? "case" : "survey";
    // نمایش کارت مناسب هر نوع فرم — همهٔ فرم‌ها از همین صفحه مدیریت می‌شوند
    var isCase = currentKind === "case";
    $("surveyCards").hidden = isCase;
    $("contactsCard").hidden = isCase;
    $("acuteCards").hidden = !isCase;
    reload();
    reloadTexts();
  }

  function renderAcuteList(kind, rows) {
    var box = $(kind === "risk" ? "riskList" : (kind === "referral" ? "refList" : "sevList"));
    if (!rows.length) { box.innerHTML = '<span class="muted">گزینه‌ای ثبت نشده است.</span>'; return; }
    box.innerHTML = rows.map(function (o) {
      return '<div class="tmrow' + (o.is_active ? "" : " inactive") + '" data-kind="' + kind + '" data-id="' + o.id + '">' +
        '<span class="txt">' + o.text + '</span>' +
        miniBtns(kind, o) +
        '</div>';
    }).join("");
  }

  function reloadAcute() {
    return window.S.fetchJSON(API("/template/acute-options?kind=risk")).then(function (rs) {
      return window.S.fetchJSON(API("/template/acute-options?kind=referral")).then(function (fs) {
        return window.S.fetchJSON(API("/template/acute-options?kind=severity")).then(function (sv) {
          renderAcuteList("risk", rs);
          renderAcuteList("referral", fs);
          renderAcuteList("severity", sv);
        });
      });
    });
  }

  // ---------- کارت متون و برچسب‌های فرم (نسخهٔ 1.15.0) ----------
  function reloadTexts() {
    return window.S.fetchJSON(API("/template/form-texts?form=" + encodeURIComponent(currentForm))).then(function (rows) {
      var box = $("textsList");
      box.innerHTML = rows.map(function (t) {
        return '<div class="field"><label>' + t.label + '</label>' +
          '<input type="text" data-textname="' + t.name + '" value="' +
          String(t.value).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;") + '"></div>';
      }).join("");
    });
  }

  function saveTexts() {
    var values = {};
    document.querySelectorAll('#textsList input[data-textname]').forEach(function (inp) {
      values[inp.getAttribute("data-textname")] = inp.value.trim();
    });
    window.S.fetchJSON(API("/template/form-texts"), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ form: currentForm, values: values })
    }).then(function (res) {
      window.S.toast(res.message || "متون فرم ذخیره شد.", "ok");
      reloadTexts();
    }).catch(function (e) {
      window.S.toast((e && e.message) ? e.message : "ذخیرهٔ متون ناموفق بود.", "err");
    });
  }

  function parseToken(token) {
    var parts = token.split(":");
    return { kind: parts[0], id: parseInt(parts[1], 10) };
  }

  function move(token, direction) {
    var t = parseToken(token);
    var p;
    if (currentKind === "case") {
      p = window.S.fetchJSON(API("/template/acute-options/" + t.id + "/move"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ direction: direction })
      });
    } else {
      var path = t.kind === "q" ? "/template/questions/" + t.id + "/move" : "/template/contact-options/" + t.id + "/move";
      p = window.S.fetchJSON(API(path), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ direction: direction, form: currentForm })
      });
    }
    p.then(reload).catch(function (e) { window.S.toast((e && e.message) ? e.message : "جابه‌جایی ناموفق بود.", "err"); });
  }

  function editText(token) {
    var t = parseToken(token);
    var kindLabel = (currentKind === "case") ? t.kind : (t.kind === "q" ? "q" : "c");
    var row = document.querySelector('.tmrow[data-kind="' + kindLabel + '"][data-id="' + t.id + '"] .txt');
    if (!row) return;
    var current = row.childNodes[0].textContent.trim();
    var val = window.prompt("متن جدید را وارد کنید (پاسخ‌های قبلی از متن مستقل می‌مانند):", current);
    if (val === null) return;
    val = val.trim();
    if (val.length < 2) { window.S.toast("متن باید حداقل ۲ نویسه باشد.", "err"); return; }
    var path;
    if (currentKind === "case") path = "/template/acute-options/" + t.id;
    else path = t.kind === "q" ? "/template/questions/" + t.id : "/template/contact-options/" + t.id;
    window.S.fetchJSON(API(path), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: val })
    }).then(function () {
      window.S.toast("متن به‌روزرسانی شد.", "ok");
      reload();
    }).catch(function (e) { window.S.toast((e && e.message) ? e.message : "ذخیرهٔ متن ناموفق بود.", "err"); });
  }

  function toggleActive(token) {
    var t = parseToken(token);
    var kindLabel = (currentKind === "case") ? t.kind : (t.kind === "q" ? "q" : "c");
    var rowEl = document.querySelector('.tmrow[data-kind="' + kindLabel + '"][data-id="' + t.id + '"]');
    var nowInactive = rowEl && rowEl.classList.contains("inactive");
    var path;
    if (currentKind === "case") path = "/template/acute-options/" + t.id;
    else path = t.kind === "q" ? "/template/questions/" + t.id : "/template/contact-options/" + t.id;
    window.S.fetchJSON(API(path), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_active: !!nowInactive })
    }).then(reload).catch(function (e) { window.S.toast((e && e.message) ? e.message : "تغییر وضعیت ناموفق بود.", "err"); });
  }

  // حذف کامل — نسخهٔ 1.15.0 (با تأیید؛ اگر پاسخ ثبت‌شده دارد سرور اجازه نمی‌دهد)
  function deleteItem(token) {
    var t = parseToken(token);
    if (!window.confirm("این مورد برای همیشه حذف شود؟\n\nاگر در رکوردهای ثبت‌شده استفاده شده باشد، سرور حذف را رد می‌کند و می‌توانید فقط غیرفعالش کنید.")) return;
    var path;
    if (currentKind === "case") path = "/template/acute-options/" + t.id;
    else path = t.kind === "q" ? "/template/questions/" + t.id : "/template/contact-options/" + t.id;
    window.S.fetchJSON(API(path), { method: "DELETE" }).then(function (res) {
      window.S.toast(res.message || "حذف شد.", "ok");
      reload();
    }).catch(function (e) {
      window.S.toast((e && e.message) ? e.message : "حذف ناموفق بود.", "err");
    });
  }

  function setRequires(id, value) {
    window.S.fetchJSON(API("/template/contact-options/" + id), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ requires_answers: value })
    }).then(function () {
      window.S.toast("تنظیم الزام تکمیل جدول به‌روزرسانی شد.", "ok");
      reload();
    }).catch(function (e) { window.S.toast((e && e.message) ? e.message : "ثبت تنظیم ناموفق بود.", "err"); });
  }

  document.addEventListener("click", function (ev) {
    var el;
    if ((el = ev.target.closest("[data-up]"))) return move(el.getAttribute("data-up"), "up");
    if ((el = ev.target.closest("[data-down]"))) return move(el.getAttribute("data-down"), "down");
    if ((el = ev.target.closest("[data-edit]"))) return editText(el.getAttribute("data-edit"));
    if ((el = ev.target.closest("[data-toggle]"))) return toggleActive(el.getAttribute("data-toggle"));
    if ((el = ev.target.closest("[data-del]"))) return deleteItem(el.getAttribute("data-del"));
  });

  document.addEventListener("change", function (ev) {
    var el;
    if ((el = ev.target.closest("[data-requires]"))) return setRequires(el.getAttribute("data-requires"), el.checked);
  });

  document.addEventListener("DOMContentLoaded", function () {
    // ---------- جای‌گذاری گروهی (چسباندن سؤال‌های فرم اصلی از Word) ----------
    var bulkKind = "q";
    var bulkModal = $("bulkModal");
    function openBulk(kind) {
      bulkKind = kind;
      if (kind === "q") {
        $("bulkTitle").textContent = "جای‌گذاری گروهی سؤال‌ها";
        $("bulkText").placeholder = "سؤال اول\nسؤال دوم\nسؤال سوم";
      } else {
        $("bulkTitle").textContent = "جای‌گذاری گروهی وضعیت‌های تماس";
        $("bulkText").placeholder = "وضعیت اول\nوضعیت دوم";
      }
      // پیش‌فرض: متن‌های فعال فعلی — تا کاربر بتواند فقط چند سطر را اصلاح کند
      var rows = document.querySelectorAll('#' + (kind === "q" ? "qList" : "cList") + ' .tmrow:not(.inactive) .txt');
      var lines = [];
      rows.forEach(function (r) { lines.push(r.childNodes[0].textContent.trim()); });
      $("bulkText").value = lines.join("\n");
      bulkModal.hidden = false;
      $("bulkText").focus();
    }
    $("bulkQBtn").addEventListener("click", function () { openBulk("q"); });
    $("bulkCBtn").addEventListener("click", function () { openBulk("c"); });
    $("bulkCancel").addEventListener("click", function () { bulkModal.hidden = true; });
    bulkModal.addEventListener("click", function (ev) { if (ev.target === bulkModal) bulkModal.hidden = true; });
    $("bulkApply").addEventListener("click", function () {
      var lines = $("bulkText").value.split(/\r?\n/).map(function (s) { return s.trim(); }).filter(Boolean);
      if (!lines.length) { window.S.toast("حداقل یک سطر لازم است.", "err"); return; }
      var path = bulkKind === "q" ? "/template/questions/bulk" : "/template/contact-options/bulk";
      window.S.fetchJSON(API(path), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ texts: lines, form: currentForm })
      }).then(function (res) {
        bulkModal.hidden = true;
        window.S.toast(res.replaced + " مورد جای‌گذاری شد.", "ok");
        reload();
      }).catch(function (e) {
        window.S.toast((e && e.message) ? e.message : "جای‌گذاری ناموفق بود.", "err");
      });
    });

    $("addQBtn").addEventListener("click", function () {
      var text = $("newQ").value.trim();
      if (text.length < 2) { window.S.toast("متن سؤال را وارد کنید.", "err"); return; }
      window.S.fetchJSON(API("/template/questions"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text, form: currentForm })
      }).then(function () {
        $("newQ").value = "";
        window.S.toast("سؤال جدید افزوده شد.", "ok");
        reload();
      }).catch(function (e) { window.S.toast((e && e.message) ? e.message : "افزودن ناموفق بود.", "err"); });
    });
    $("addCBtn").addEventListener("click", function () {
      var text = $("newC").value.trim();
      if (text.length < 2) { window.S.toast("متن وضعیت تماس را وارد کنید.", "err"); return; }
      window.S.fetchJSON(API("/template/contact-options"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text, requires_answers: $("newCRequires").checked, form: currentForm })
      }).then(function () {
        $("newC").value = "";
        window.S.toast("وضعیت تماس جدید افزوده شد.", "ok");
        reload();
      }).catch(function (e) { window.S.toast((e && e.message) ? e.message : "افزودن ناموفق بود.", "err"); });
    });
    // ---------- گزینه‌های فرم مورد حاد (نوع خطر / نوع ارجاع) ----------
    function addAcute(kind, inputId) {
      var text = $(inputId).value.trim();
      if (text.length < 2) { window.S.toast("متن گزینه را وارد کنید.", "err"); return; }
      window.S.fetchJSON(API("/template/acute-options"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: kind, text: text })
      }).then(function () {
        $(inputId).value = "";
        window.S.toast("گزینهٔ جدید افزوده شد.", "ok");
        reload();
      }).catch(function (e) {
        window.S.toast((e && e.message) ? e.message : "افزودن ناموفق بود.", "err");
      });
    }
    $("addRiskBtn").addEventListener("click", function () { addAcute("risk", "newRisk"); });
    $("addRefBtn").addEventListener("click", function () { addAcute("referral", "newRef"); });
    $("addSevBtn").addEventListener("click", function () { addAcute("severity", "newSev"); });
    $("saveTextsBtn").addEventListener("click", function () { saveTexts(); });
    // ---------- انتخاب فرم ----------
    var sel = $("formSelect");
    if (sel) {
      sel.value = currentForm;
      sel.addEventListener("change", function () { setForm(sel.value); });
    }

    reload();
    reloadTexts();
  });
})();
