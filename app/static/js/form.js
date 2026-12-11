/* منطق فرم نظرسنجی: استان/شهرستان وابسته، تاریخ جلالی، اعتبارسنجی، ذخیره و ویرایش */
(function () {
  var boot = window.__BOOT__ || {};
  var API = window.S.api;
  var $ = function (id) { return document.getElementById(id); };

  var MONTH_LENS = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29];
  var MONTH_NAMES = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  var recordId = boot.recordId ? parseInt(boot.recordId, 10) : null;
  var dirty = false;

  /* ---------- تاریخ جلالی ---------- */
  function isLeap(jy) { return (boot.leapYears || []).indexOf(jy) !== -1; }
  function monthLen(jy, jm) { return jm <= 6 ? 31 : (jm <= 11 ? 30 : (isLeap(jy) ? 30 : 29)); }

  function fillYearSelect(prefix, ph) {
    var sel = $(prefix + "y");
    if (ph) { var p = document.createElement("option"); p.value = ""; p.textContent = ph; sel.appendChild(p); }
    (boot.years || []).slice().sort(function (a, b) { return b - a; }).forEach(function (y) {
      var o = document.createElement("option");
      o.value = y; o.textContent = window.S.faNum(y);
      sel.appendChild(o);
    });
  }
  function fillMonthSelect(prefix, ph) {
    var sel = $(prefix + "m");
    if (ph) { var p = document.createElement("option"); p.value = ""; p.textContent = ph; sel.appendChild(p); }
    MONTH_NAMES.forEach(function (name, i) {
      var o = document.createElement("option");
      o.value = i + 1; o.textContent = name;
      sel.appendChild(o);
    });
  }
  function fillDaySelect(prefix, ph) {
    var jy = +$(prefix + "y").value, jm = +$(prefix + "m").value, jd = +$(prefix + "d").value;
    var sel = $(prefix + "d");
    sel.innerHTML = "";
    if (ph) { var p = document.createElement("option"); p.value = ""; p.textContent = ph; sel.appendChild(p); }
    var len = monthLen(jy, jm);
    for (var d = 1; d <= len; d++) {
      var o = document.createElement("option");
      o.value = d; o.textContent = window.S.faNum(d, 2);
      sel.appendChild(o);
    }
    if (jd && jd <= len) sel.value = jd;
  }
  function getDateStr(prefix) {
    var jy = $(prefix + "y").value, jm = $(prefix + "m").value, jd = $(prefix + "d").value;
    if (!jy || !jm || !jd) return "";
    return jy + "/" + String(jm).padStart(2, "0") + "/" + String(jd).padStart(2, "0");
  }
  function setDateStr(str, prefix) {
    if (!str) return;
    prefix = prefix || "j"; // پیش‌فرض: تاریخ نظرسنجی
    var parts = window.S.toEnDigits(str).trim().split("/");
    if (parts.length !== 3) return;
    $(prefix + "y").value = parts[0];
    $(prefix + "m").value = String(parseInt(parts[1], 10));
    fillDaySelect(prefix, prefix === "s" ? "روز…" : "");
    $(prefix + "d").value = String(parseInt(parts[2], 10));
  }
  /* خالی‌کردن تاریخ اختیاری (مثل تاریخ دریافت خدمت) */
  function clearDate(prefix) {
    $(prefix + "y").value = "";
    $(prefix + "m").value = "";
    fillDaySelect(prefix, prefix === "s" ? "روز…" : "");
    $(prefix + "d").value = "";
  }

  /* ---------- استان و شهرستان — بدون async/await (مرورگرهای قدیمی) ---------- */
  function loadProvinces(selectedId) {
    return window.S.fetchJSON(API("/provinces")).then(function (provinces) {
      var sel = $("province_id");
      provinces.forEach(function (p) {
        var o = document.createElement("option");
        o.value = p.id; o.textContent = p.name;
        sel.appendChild(o);
      });
      if (selectedId) sel.value = selectedId;
      // کاربرِ دارای محدودیت استانی (نسخهٔ 1.8.0): سرور فقط استان خودش را می‌فرستد —
      // اگر انتخاب‌شده‌ای نبود، همان استان تنها به‌صورت خودکار انتخاب می‌شود
      if (!selectedId && provinces.length === 1) {
        sel.value = provinces[0].id;
        return loadCounties(provinces[0].id);
      }
    });
  }

  function loadCounties(provinceId, selectedId) {
    var sel = $("county_id");
    sel.innerHTML = "";
    var ph = document.createElement("option");
    ph.value = "";
    ph.textContent = provinceId ? "انتخاب شهرستان…" : "ابتدا استان را انتخاب کنید…";
    sel.appendChild(ph);
    if (!provinceId) { sel.disabled = true; return Promise.resolve(); }
    sel.disabled = false;
    return window.S.fetchJSON(API("/counties?province_id=" + provinceId)).then(function (counties) {
      counties.forEach(function (c) {
        var o = document.createElement("option");
        o.value = c.id; o.textContent = c.name;
        sel.appendChild(o);
      });
      if (selectedId) sel.value = selectedId;
    });
  }

  /* ---------- وضعیت تماس و قفل جدول ---------- */
  function contactRequiresAnswers() {
    var checked = document.querySelector('input[name="contact_option_id"]:checked');
    return checked ? checked.getAttribute("data-requires") === "1" : null; // null = هنوز انتخاب نشده
  }

  function refreshRatingLock() {
    var req = contactRequiresAnswers();
    var table = $("qtableWrap");
    if (req === false) {
      table.classList.add("disabled");
      $("ratingNote").textContent =
        "برای این وضعیت تماس، تکمیل جدول نظرسنجی لازم نیست و گزینه‌ها غیرفعال شده‌اند.";
    } else {
      table.classList.remove("disabled");
      $("ratingNote").textContent =
        "برای هر سؤال فقط یک گزینه قابل انتخاب است." +
        (req === true ? " تکمیل همه سؤال‌ها برای این وضعیت تماس الزامی است." : "");
    }
  }

  /* ---------- خطاها کنار فیلد ---------- */
  function clearErrors() {
    document.querySelectorAll(".field.invalid").forEach(function (f) { f.classList.remove("invalid"); });
    document.querySelectorAll(".field .err").forEach(function (e) { e.textContent = ""; });
  }
  function showErrors(errors) {
    clearErrors();
    var firstBox = null;
    Object.keys(errors || {}).forEach(function (key) {
      var box = $("f-" + key);
      if (!box) return;
      box.classList.add("invalid");
      var err = box.querySelector(".err");
      if (err) err.textContent = errors[key];
      if (!firstBox) firstBox = box;
    });
    // نسخهٔ 1.17.0: رفتن به اولین فیلد خطادار — روی موبایل خطاها پایین صفحه
    // دیده نمی‌شد و کاربر فکر می‌کرد «فرم ذخیره نمی‌شود» بدون دانستن علت
    if (firstBox) {
      try { firstBox.scrollIntoView({ behavior: "smooth", block: "center" }); }
      catch (e) { try { firstBox.scrollIntoView(true); } catch (e2) { /* قدیمی */ } }
      var input = firstBox.querySelector("input, select, textarea");
      if (input) { try { input.focus(); } catch (e) { /* قدیمی */ } }
    }
  }
  function setFieldError(key, msg) { showErrors({}); showErrors((function () { var e = {}; e[key] = msg; return e; })()); }

  /* ---------- اعتبارسنجی سمت مرورگر (بازخورد سریع؛ کنترل اصلی سمت سرور است) ---------- */
  function validateClient() {
    var errors = {};
    var fn = $("first_name").value.trim();
    var ln = $("last_name").value.trim();
    if (fn.length < 2) errors.first_name = "نام را وارد کنید (حداقل ۲ نویسه).";
    if (ln.length < 2) errors.last_name = "نام خانوادگی را وارد کنید (حداقل ۲ نویسه).";
    var code = window.S.toEnDigits($("national_code").value).trim();
    if (!/^[0-9]{8,10}$/.test(code)) {
      errors.national_code = "کد ملی باید ۸ تا ۱۰ رقم باشد.";
    } else if (!window.S.checkCodeMeli(code)) {
      errors.national_code = "کد ملی معتبر نیست؛ رقم کنترل (رقم آخر) با سایر ارقام همخوان نیست.";
    }
    var phone = window.S.toEnDigits($("phone").value).trim();
    if (!/^09[0-9]{9}$/.test(phone)) errors.phone = "شماره تماس باید ۱۱ رقم و با ۰۹ شروع شود.";
    if (!$("province_id").value) errors.province_id = "استان را انتخاب کنید.";
    if (!$("county_id").value) errors.county_id = "شهرستان را انتخاب کنید.";
    if (!getDateStr("j")) errors.survey_date = "تاریخ را انتخاب کنید.";
    var contact = document.querySelector('input[name="contact_option_id"]:checked');
    if (!contact) errors.contact_option_id = "وضعیت تماس را انتخاب کنید.";
    if (contact && contact.getAttribute("data-requires") === "1") {
      var qids = (boot.questions || []).map(function (q) { return q.id; });
      for (var i = 0; i < qids.length; i++) {
        if (!document.querySelector('input[name="q' + qids[i] + '"]:checked')) {
          errors.answers = "برای همه سؤال‌های جدول یک گزینه انتخاب کنید (وضعیت تماس انتخابی الزامی است).";
          break;
        }
      }
    }
    return errors;
  }

  /* ---------- جمع‌آوری و ارسال ---------- */
  function collect() {
    var answers = [];
    (boot.questions || []).forEach(function (q) {
      var sel = document.querySelector('input[name="q' + q.id + '"]:checked');
      if (sel) answers.push({ question_id: q.id, value: sel.value });
    });
    var payload = {
      form_key: boot.formKey || "tel",
      first_name: $("first_name").value,
      last_name: $("last_name").value,
      national_code: window.S.toEnDigits($("national_code").value).trim(),
      phone: window.S.toEnDigits($("phone").value).trim(),
      province_id: $("province_id").value || null,
      county_id: $("county_id").value || null,
      survey_date: getDateStr("j"),
      contact_option_id: (document.querySelector('input[name="contact_option_id"]:checked') || {}).value || null,
      counselor: $("counselor").value.trim(),
      service_type: $("service_type").value.trim(),
      service_date: getDateStr("s"),
      supervisor_name: $("supervisor_name").value.trim(),
      supervisor_signature: $("supervisor_signature").value.trim(),
      criticism: $("criticism").value.trim(),
      answers: answers
    };
    /* نقاط قوت/پیشنهاد بهبود فقط در فرم تلفنی هستند؛ در فرم فردی ارسال نمی‌شوند تا
       مقدار قدیمی رکوردهای تلفنی هنگام ویرایش سرنشین بماند (PATCH حفظ می‌کند) */
    if ($("strengths")) payload.strengths = $("strengths").value.trim();
    if ($("strengths_extra")) payload.strengths_extra = $("strengths_extra").value.trim();
    if ($("improvement")) payload.improvement = $("improvement").value.trim();
    if ($("improvement_extra")) payload.improvement_extra = $("improvement_extra").value.trim();
    return payload;
  }

  function fillForm(rec) {
    $("first_name").value = rec.first_name;
    $("last_name").value = rec.last_name;
    $("national_code").value = rec.national_code;
    $("phone").value = rec.phone;
    $("counselor").value = rec.counselor || "";
    $("service_type").value = rec.service_type || "";
    /* تاریخ دریافت خدمت اختیاری است؛ مقدار قدیمیِ غیرتاریخی در کادرها جا نمی‌شود و خالی می‌ماند */
    setDateStr(rec.service_date || "", "s");
    $("supervisor_name").value = rec.supervisor_name || "";
    $("supervisor_signature").value = rec.supervisor_signature || "";
    if (rec.criticism !== undefined && $("criticism")) $("criticism").value = rec.criticism || "";
    loadProvinces(rec.province.id).then(function () {
      return loadCounties(rec.province.id, rec.county.id);
    });
    setDateStr(rec.survey_date_jalali);
    /* نقاط قوت/پیشنهاد بهبود — فقط در فرم تلفنی این فیلدها در صفحه هستند */
    if (rec.strengths !== undefined && $("strengths")) $("strengths").value = rec.strengths || "";
    if (rec.strengths_extra !== undefined && $("strengths_extra")) $("strengths_extra").value = rec.strengths_extra || "";
    if (rec.improvement !== undefined && $("improvement")) $("improvement").value = rec.improvement || "";
    if (rec.improvement_extra !== undefined && $("improvement_extra")) $("improvement_extra").value = rec.improvement_extra || "";
    if (rec.contact_option) {
      var r = document.querySelector('input[name="contact_option_id"][value="' + rec.contact_option.id + '"]');
      if (!r && rec.contact_option.text) {
        r = document.querySelector('input[name="contact_option_id"][data-ctext="' + rec.contact_option.text.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]');
      }
      if (r) r.checked = true;
    }
    (rec.answers || []).forEach(function (a) {
      // اول تطبیق با شناسهٔ سؤال؛ برای رکوردهای قدیمی (پیش از همگام‌سازی الگو)
      // تطبیق با متن سؤالِ ذخیره‌شده تا تیک‌ها در حالت ویرایش هم دیده شوند
      var r = document.querySelector('input[name="q' + a.question_id + '"][value="' + a.value + '"]');
      if (!r && a.question_text) {
        var sel = 'tr[data-qtext="' + a.question_text.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]';
        var row = document.querySelector(sel);
        if (row) r = row.querySelector('input[value="' + a.value + '"]');
      }
      if (r) r.checked = true;
    });
    refreshRatingLock();
  }

  function loadRecord(id) {
    return window.S.fetchJSON(API("/surveys/" + id)).then(function (rec) {
      /* رکورد متعلق به فرم دیگری است — به صفحهٔ ثبت همان فرم می‌رویم */
      if (boot.formKey && rec.form_key && rec.form_key !== boot.formKey) {
        window.location.replace((window.__PREFIX__ || "/app") + "/form/" + rec.form_key + "?id=" + rec.id);
        return;
      }
      fillForm(rec);
      recordId = rec.id;
      $("formTitle").textContent = "ویرایش " + (boot.formTitle || "فرم نظرسنجی") + " — رکورد " + window.S.faNum(rec.id);
      $("editBadge").innerHTML = "در حال ویرایش رکورد شماره <bdi>" + rec.id + "</bdi>؛ پس از ذخیره، تغییرات جایگزین می‌شود.";
    }).catch(function (e) {
      window.S.toast(e.message, "err");
    });
  }

  function resetForm() {
    $("surveyForm").reset();
    $("county_id").innerHTML = '<option value="">ابتدا استان را انتخاب کنید…</option>';
    $("county_id").disabled = true;
    clearDate("s");
    clearErrors();
    refreshRatingLock();
    recordId = null;
    dirty = false;
    $("formTitle").textContent = "ثبت " + (boot.formTitle || "فرم نظرسنجی");
    $("editBadge").textContent = "";
    var t = boot.todayJalali || "";
    if (t) setDateStr(t);
    window.history.replaceState(null, "", window.location.pathname);
  }

  $("surveyForm").addEventListener("submit", function (ev) {
    ev.preventDefault();
    clearErrors();
    var errs = validateClient();
    if (Object.keys(errs).length) {
      showErrors(errs);
      window.S.toast("لطفاً خطاهای مشخص‌شده را اصلاح کنید.", "err");
      return;
    }
    var btn = $("saveBtn");
    btn.disabled = true;               // جلوگیری از ارسال تکراری
    $("saveState").textContent = "در حال ذخیره…";
    var payload = collect();
    var req = recordId
      ? window.S.fetchJSON(API("/surveys/" + recordId), {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        })
      : window.S.fetchJSON(API("/surveys"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
    req.then(function (res) {
      dirty = false;
      window.S.toast(res.message + " (شناسه رکورد: " + res.id + ")", "ok");
      $("saveState").textContent = "";
      if (!recordId) {
        // پس از ذخیرهٔ جدید، به حالت ویرایش همان رکورد می‌رویم تا شناسه دیده شود
        window.history.replaceState(null, "", "?id=" + res.id);
        recordId = res.id;
        $("formTitle").textContent = "ویرایش فرم نظرسنجی — رکورد " + window.S.faNum(res.id);
        $("editBadge").innerHTML = "رکورد جدید با شناسه <bdi>" + res.id + "</bdi> ذخیره شد؛ می‌توانید ویرایش یا چاپ کنید:";
      }
    }).catch(function (e) {
      // در خطای شبکه یا دیتابیس، اطلاعات فرم باقی می‌ماند و امکان تلاش مجدد هست
      showErrors(e.errors || {});
      window.S.toast(e.message, "err");
      $("saveState").textContent = "";
    }).then(function () {
      btn.disabled = false;
    });
  });

  $("clearBtn").addEventListener("click", function () {
    if (dirty && !window.S.confirmAction("تغییرات ذخیره‌نشده وجود دارد؛ اطلاعات فرم جاری پاک شود؟")) return;
    resetForm();
    window.S.toast("فرم برای ثبت جدید آماده شد (هیچ رکوردی حذف نشد).", "ok");
  });

  window.addEventListener("beforeunload", function (ev) {
    if (dirty) { ev.preventDefault(); ev.returnValue = ""; }
  });

  /* ---------- شروع — بدون async/await (مرورگرهای قدیمی) ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    fillYearSelect("j");
    fillMonthSelect("j");
    fillDaySelect("j");
    fillYearSelect("s", "سال…");
    fillMonthSelect("s", "ماه…");
    fillDaySelect("s", "روز…");
    var t = boot.todayJalali || "";
    if (t) setDateStr(t, "j");

    loadProvinces().then(function () {
      $("province_id").addEventListener("change", function () {
        loadCounties(this.value || null);
        // با تغییر استان، شهرستان قبلیِ نامرتبط پاک می‌شود
      });
      ["jy", "jm"].forEach(function (id) {
        $(id).addEventListener("change", function () { fillDaySelect("j"); });
      });
      ["sy", "sm"].forEach(function (id) {
        $(id).addEventListener("change", function () { fillDaySelect("s", "روز…"); });
      });
      $("todayBtn").addEventListener("click", function () { setDateStr(boot.todayJalali, "j"); });
      $("svcClearBtn").addEventListener("click", function () { clearDate("s"); });

      // اعتبارسنجی زندهٔ کد ملی با الگوریتم اصلاح‌شده (بلافاصله پس از خروج از فیلد)
      $("national_code").addEventListener("change", function () {
        var code = window.S.toEnDigits(this.value).trim();
        var box = $("f-national_code");
        var err = box.querySelector(".err");
        if (!code) { box.classList.remove("invalid"); if (err) err.textContent = ""; return; }
        if (!/^[0-9]{8,10}$/.test(code) || !window.S.checkCodeMeli(code)) {
          box.classList.add("invalid");
          if (err) err.textContent = "کد ملی معتبر نیست؛ رقم کنترل (رقم آخر) با سایر ارقام همخوان نیست.";
        } else {
          box.classList.remove("invalid");
          if (err) err.textContent = "";
        }
      });
      document.querySelectorAll('input[name="contact_option_id"]').forEach(function (r) {
        r.addEventListener("change", refreshRatingLock);
      });
      $("surveyForm").addEventListener("input", function () { dirty = true; });
      $("surveyForm").addEventListener("change", function () { dirty = true; });

      refreshRatingLock();
      if (recordId) return loadRecord(recordId);
    }).catch(function (e) {
      window.S.toast(e.message, "err");
    });
  });
})();
