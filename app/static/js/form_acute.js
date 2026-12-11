/* منطق فرم ارزیابی و مدیریت مورد حاد (حضوری) — تاریخ جلالی، استان/شهرستان،
   چک‌باکس‌های نوع خطر/نوع ارجاع/شدت و فوریت، ذخیره و ویرایش (نسخهٔ 1.11.0) */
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
    prefix = prefix || "j"; // پیش‌فرض: تاریخ فرم
    var parts = window.S.toEnDigits(str).trim().split("/");
    if (parts.length !== 3) return;
    $(prefix + "y").value = parts[0];
    $(prefix + "m").value = String(parseInt(parts[1], 10));
    fillDaySelect(prefix, prefix === "s" ? "روز…" : "");
    $(prefix + "d").value = String(parseInt(parts[2], 10));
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
      // کاربرِ دارای محدودیت استانی: سرور فقط استان خودش را می‌فرستد —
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
    // نسخهٔ 1.17.0: رفتن به اولین فیلد خطادار — روی موبایل خطاها دیده نمی‌شد
    if (firstBox) {
      try { firstBox.scrollIntoView({ behavior: "smooth", block: "center" }); }
      catch (e) { try { firstBox.scrollIntoView(true); } catch (e2) { /* قدیمی */ } }
      var input = firstBox.querySelector("input, select, textarea");
      if (input) { try { input.focus(); } catch (e) { /* قدیمی */ } }
    }
  }

  /* ---------- شدت و فوریت: فقط یک گزینه ---------- */
  function bindSeverity() {
    var boxes = document.querySelectorAll('input[name="severity"]');
    boxes.forEach(function (cb) {
      cb.addEventListener("change", function () {
        if (cb.checked) {
          boxes.forEach(function (o) { if (o !== cb) o.checked = false; });
        }
      });
    });
  }

  function checkedValues(name) {
    var out = [];
    document.querySelectorAll('input[name="' + name + '"]:checked').forEach(function (cb) {
      out.push(cb.value);
    });
    return out;
  }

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
    var age = window.S.toEnDigits($("age").value).trim();
    if (age && !/^[0-9]{1,3}$/.test(age)) errors.age = "سن باید فقط عدد باشد.";
    var phone = window.S.toEnDigits($("phone").value).trim();
    if (!/^09[0-9]{9}$/.test(phone)) errors.phone = "شماره تماس باید ۱۱ رقم و با ۰۹ شروع شود.";
    if (!$("province_id").value) errors.province_id = "استان را انتخاب کنید.";
    if (!$("county_id").value) errors.county_id = "شهرستان را انتخاب کنید.";
    if (!getDateStr("j")) errors.survey_date = "تاریخ را انتخاب کنید.";
    return errors;
  }

  /* ---------- جمع‌آوری و ارسال ---------- */
  function collect() {
    var severity = checkedValues("severity");
    var acute = {
      age: window.S.toEnDigits($("age").value).trim(),
      address: $("address").value.trim(),
      risk_types: checkedValues("risk_types"),
      risk_other: $("risk_other").value.trim(),
      referral_types: checkedValues("referral_types"),
      referral_other: $("referral_other").value.trim(),
      severity: severity.length ? severity[severity.length - 1] : "",
      current_danger: $("current_danger").value.trim(),
      psych_disorders: $("psych_disorders").value.trim(),
      hospitalization: $("hospitalization").value.trim(),
      suicide_attempt: $("suicide_attempt").value.trim(),
      risk_factors: $("risk_factors").value.trim(),
      protective_factors: $("protective_factors").value.trim(),
      immediate_action: $("immediate_action").value.trim(),
      notify_person: $("notify_person").value.trim(),
      referral_datetime: $("referral_datetime").value.trim(),
      referral_destination: $("referral_destination").value.trim(),
      contact_result: $("contact_result").value.trim()
    };
    return {
      form_key: boot.formKey || "acute",
      first_name: $("first_name").value,
      last_name: $("last_name").value,
      national_code: window.S.toEnDigits($("national_code").value).trim(),
      phone: window.S.toEnDigits($("phone").value).trim(),
      province_id: $("province_id").value || null,
      county_id: $("county_id").value || null,
      survey_date: getDateStr("j"),
      contact_option_id: null,
      supervisor_name: $("supervisor_name").value.trim(),
      supervisor_signature: $("supervisor_signature").value.trim(),
      criticism: $("criticism") ? $("criticism").value.trim() : "",
      acute_data: acute,
      answers: []
    };
  }

  function fillForm(rec) {
    $("first_name").value = rec.first_name;
    $("last_name").value = rec.last_name;
    $("national_code").value = rec.national_code;
    $("phone").value = rec.phone;
    $("supervisor_name").value = rec.supervisor_name || "";
    $("supervisor_signature").value = rec.supervisor_signature || "";
    if ($("criticism")) $("criticism").value = rec.criticism || "";
    loadProvinces(rec.province.id).then(function () {
      return loadCounties(rec.province.id, rec.county.id);
    });
    setDateStr(rec.survey_date_jalali);
    var a = rec.acute_data || {};
    $("age").value = a.age || "";
    $("address").value = a.address || "";
    (a.risk_types || []).forEach(function (t) {
      var cb = document.querySelector('input[name="risk_types"][value="' + t.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]');
      if (cb) cb.checked = true;
    });
    $("risk_other").value = a.risk_other || "";
    (a.referral_types || []).forEach(function (t) {
      var cb = document.querySelector('input[name="referral_types"][value="' + t.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]');
      if (cb) cb.checked = true;
    });
    $("referral_other").value = a.referral_other || "";
    if (a.severity) {
      var cb = document.querySelector('input[name="severity"][value="' + a.severity.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]');
      if (cb) cb.checked = true;
    }
    $("current_danger").value = a.current_danger || "";
    $("psych_disorders").value = a.psych_disorders || "";
    $("hospitalization").value = a.hospitalization || "";
    $("suicide_attempt").value = a.suicide_attempt || "";
    $("risk_factors").value = a.risk_factors || "";
    $("protective_factors").value = a.protective_factors || "";
    $("immediate_action").value = a.immediate_action || "";
    $("notify_person").value = a.notify_person || "";
    $("referral_datetime").value = a.referral_datetime || "";
    $("referral_destination").value = a.referral_destination || "";
    $("contact_result").value = a.contact_result || "";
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
      $("formTitle").textContent = "ویرایش " + (boot.formTitle || "فرم") + " — رکورد " + window.S.faNum(rec.id);
      $("editBadge").innerHTML = "در حال ویرایش رکورد شماره <bdi>" + rec.id + "</bdi>؛ پس از ذخیره، تغییرات جایگزین می‌شود.";
    }).catch(function (e) {
      window.S.toast(e.message, "err");
    });
  }

  function resetForm() {
    $("surveyForm").reset();
    $("county_id").innerHTML = '<option value="">ابتدا استان را انتخاب کنید…</option>';
    $("county_id").disabled = true;
    clearErrors();
    recordId = null;
    dirty = false;
    $("formTitle").textContent = "ثبت " + (boot.formTitle || "فرم");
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
        $("formTitle").textContent = "ویرایش فرم — رکورد " + window.S.faNum(res.id);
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
    var t = boot.todayJalali || "";
    if (t) setDateStr(t);

    loadProvinces().then(function () {
      $("province_id").addEventListener("change", function () {
        loadCounties(this.value || null);
        // با تغییر استان، شهرستان قبلیِ نامرتبط پاک می‌شود
      });
      ["jy", "jm"].forEach(function (id) {
        $(id).addEventListener("change", function () { fillDaySelect("j"); });
      });
      $("todayBtn").addEventListener("click", function () { setDateStr(boot.todayJalali, "j"); });

      // اعتبارسنجی زندهٔ کد ملی (بلافاصله پس از خروج از فیلد)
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

      bindSeverity();
      $("surveyForm").addEventListener("input", function () { dirty = true; });
      $("surveyForm").addEventListener("change", function () { dirty = true; });

      if (recordId) return loadRecord(recordId);
    }).catch(function (e) {
      window.S.toast(e.message, "err");
    });
  });
})();
