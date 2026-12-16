/* آرشیو رکوردها: فهرست، فیلتر، صفحه‌بندی، حذف و خروجی اکسل */
(function () {
  var API = window.S.api;
  var $ = function (id) { return document.getElementById(id); };
  var state = { page: 1, perPage: 10 };
  var contactsCache = [];
  var PERMS = window.__PERMS__ || [];
  function has(p) { return PERMS.indexOf(p) !== -1; }

  function qs() {
    var p = new URLSearchParams();
    if ($("fform").value) p.set("form", $("fform").value);
    if ($("fq").value.trim()) p.set("q", $("fq").value.trim());
    if ($("fcounselor").value) p.set("counselor", $("fcounselor").value);
    if ($("fservice").value) p.set("service_type", $("fservice").value);
    if ($("fprovince").value) p.set("province_id", $("fprovince").value);
    if ($("fcounty").value) p.set("county_id", $("fcounty").value);
    if ($("fcontact").value) p.set("contact_option_id", $("fcontact").value);
    var from = window.S.toEnDigits($("ffrom").value.trim());
    var to = window.S.toEnDigits($("fto").value.trim());
    if (from) p.set("date_from", from);
    if (to) p.set("date_to", to);
    p.set("page", state.page);
    p.set("per_page", state.perPage);
    return p.toString();
  }

  function opButtons(r) {
    var prefix = window.__PREFIX__;
    var out = '';
    if (has("edit")) out += '<a class="btn sm" title="ویرایش" href="' + prefix + '/form/' + (r.form_key || 'tel') + '?id=' + r.id + '">✏ ویرایش</a>';
    if (has("print")) {
      out += '<a class="btn sm" title="چاپ" target="_blank" href="' + prefix + '/print/' + r.id + '">🖨 چاپ</a>';
      out += '<a class="btn sm" title="PDF" href="' + API('/surveys/' + r.id + '/pdf') + '">📄 PDF</a>';
    }
    if (has("export")) out += '<a class="btn sm" title="خروجی اکسل این رکورد" href="' + API('/surveys/' + r.id + '/excel') + '">📊 اکسل</a>';
    if (has("delete")) out += '<button class="btn sm danger" title="حذف" data-del="' + r.id + '">🗑 حذف</button>';
    if (!out) return '<span class="muted">فقط مشاهده</span>';
    return out;
  }

  function render(data) {
    $("totalBadge").textContent = window.S.faNum(data.total) + " رکورد";
    var body = $("rowsBody");
    if (!data.items.length) {
      body.innerHTML = '<tr><td colspan="9" class="muted">رکوردی یافت نشد.</td></tr>';
    } else {
      body.innerHTML = data.items.map(function (r) {
        return '<tr>' +
          '<td><bdi>#' + r.id + '</bdi>' +
            (r.tracking_code ? ' <div class="muted" style="font-size:11px"><bdi>' + r.tracking_code + '</bdi></div>' : '') + '</td>' +
          '<td><span class="badge">' + (r.form_title || "") + '</span></td>' +
          '<td>' + (r.extra_data && r.extra_data.workshop_title ? '<span class="badge">' + String(r.extra_data.workshop_title).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }) + '</span> ' : '') + r.first_name + ' ' + r.last_name +
            (r.criticism ? ' <span class="badge crit" title="' + String(r.criticism).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }) + '">انتقاد/پیشنهاد</span>' : '') +
          '</td>' +
          '<td><bdi>' + r.national_code + '</bdi></td>' +
          '<td><bdi>' + r.phone + '</bdi></td>' +
          '<td>' + r.province.name + ' / ' + r.county.name + '</td>' +
          '<td><bdi>' + window.S.faNum(r.survey_date_jalali.replace(/\//g, "/")) + '</bdi></td>' +
          '<td>' + (r.contact_option ? '<span class="badge">' + r.contact_option.text + '</span>' : '—') + '</td>' +
          '<td><div class="ops">' + opButtons(r) + '</div></td>' +
          '</tr>';
      }).join("");
    }
    $("pageInfo").textContent = "صفحه " + window.S.faNum(data.page) + " از " + window.S.faNum(data.pages);

    var btns = $("pageBtns");
    btns.innerHTML = "";
    function pageBtn(label, page, opts) {
      var b = document.createElement("button");
      b.textContent = label;
      if (opts && opts.cur) b.className = "cur";
      if (opts && opts.disabled) b.disabled = true;
      b.addEventListener("click", function () { state.page = page; load(); });
      btns.appendChild(b);
    }
    var start = Math.max(1, data.page - 2), end = Math.min(data.pages, data.page + 2);
    pageBtn("«", Math.max(1, data.page - 1), { disabled: data.page <= 1 });
    for (var i = start; i <= end; i++) pageBtn(window.S.faNum(i), i, { cur: i === data.page });
    pageBtn("»", Math.min(data.pages, data.page + 1), { disabled: data.page >= data.pages });
  }

  function load() {
    $("rowsBody").innerHTML = '<tr><td colspan="9" class="muted">در حال بارگذاری…</td></tr>';
    window.S.fetchJSON(API("/surveys?" + qs())).then(function (data) {
      render(data);
    }).catch(function (e) {
      $("rowsBody").innerHTML = '<tr><td colspan="9" class="muted">' + e.message + '</td></tr>';
    });
  }

  function loadFilters() {
    var p = Promise.resolve();
    // فیلتر فرم — از فهرست فرم‌های سامانه
    var FORMS = window.__FORMS__ || [];
    FORMS.forEach(function (f) {
      var o = document.createElement("option");
      o.value = f.key; o.textContent = f.title;
      $("fform").appendChild(o);
    });
    p = p.then(function () {
      return window.S.fetchJSON(API("/provinces")).then(function (provinces) {
        provinces.forEach(function (p2) {
          var o = document.createElement("option");
          o.value = p2.id; o.textContent = p2.name;
          $("fprovince").appendChild(o);
        });
      });
    });
    p = p.then(function () {
      return window.S.fetchJSON(API("/template/contact-options")).then(function (rows) {
        contactsCache = rows || [];
        contactsCache.forEach(function (c) {
          var o = document.createElement("option");
          o.value = c.id; o.textContent = c.text;
          $("fcontact").appendChild(o);
        });
      });
    });
    // فیلترهای «مشاور» و «نوع خدمت» — اختیاری
    p = p.then(function () {
      return window.S.fetchJSON(API("/surveys/facets")).then(function (facets) {
        (facets.counselors || []).forEach(function (v) {
          var o = document.createElement("option");
          o.value = v; o.textContent = v;
          $("fcounselor").appendChild(o);
        });
      }).catch(function () { /* فیلترهای اختیاری */ });
    });
    // «نوع خدمت» — کشویی ثابت با اسامی خدمت‌ها (نسخهٔ 1.15.0)
    ["تلفنی", "فردی", "گروهی", "حاد"].forEach(function (v) {
      var o = document.createElement("option");
      o.value = v; o.textContent = v;
      $("fservice").appendChild(o);
    });
    return p;
  }

  $("fprovince").addEventListener("change", function () {
    var sel = $("fcounty");
    sel.innerHTML = '<option value="">همه</option>';
    sel.disabled = !this.value;
    if (!this.value) return;
    window.S.fetchJSON(API("/counties?province_id=" + this.value)).then(function (rows) {
      rows.forEach(function (c) {
        var o = document.createElement("option");
        o.value = c.id; o.textContent = c.name;
        sel.appendChild(o);
      });
    });
  });

  $("applyBtn").addEventListener("click", function () { state.page = 1; load(); });
  $("resetBtn").addEventListener("click", function () {
    ["fq", "ffrom", "fto"].forEach(function (id) { $(id).value = ""; });
    $("fprovince").value = ""; $("fcounty").value = ""; $("fcontact").value = "";
    $("fcounty").disabled = true;
    state.page = 1; load();
  });
  if ($("excelBtn")) {
    $("excelBtn").addEventListener("click", function () {
      var p = new URLSearchParams(qs());
      p.delete("page"); p.delete("per_page");
      window.location.href = API("/surveys/export/excel?" + p.toString());
    });
  }

  document.addEventListener("click", function (ev) {
    var del = ev.target.closest("[data-del]");
    if (del) {
      var id = del.getAttribute("data-del");
      if (!window.S.confirmAction("رکورد شماره " + id + " برای همیشه حذف شود؟ این عمل بازگشت‌پذیر نیست.")) return;
      window.S.fetchJSON(API("/surveys/" + id), { method: "DELETE" }).then(function () {
        window.S.toast("رکورد حذف شد.", "ok");
        load();
      }).catch(function (e) {
        window.S.toast(e.message, "err");
      });
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    loadFilters().then(load);
  });
})();
