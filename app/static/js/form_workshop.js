/* منطق «فرم ارزشیابی کارگاه‌های آموزشی» — نسخهٔ 1.20.0
   استان/شهرستان وابسته، دو تاریخ جلالی، جدول چهارگزینه‌ای،
   گزینه‌های اطلاع‌رسانی چندانتخابی، انتقادات اختیاری و کد پیگیری */
(function () {
  var boot = window.__BOOT__ || {};
  var API = window.S.api;
  var $ = function (id) { return document.getElementById(id); };

  var MONTH_LENS = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29];
  var MONTH_NAMES = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  var recordId = boot.recordId ? parseInt(boot.recordId, 10) : null;
  var dirty = false;

  /* ---------- تاریخ جلالی (بدون async/await — مرورگرهای قدیمی) ---------- */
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
  function fillDaySelect(prefix) {
    var jy = +$(prefix + "y").value, jm = +$(prefix + "m").value, jd = +$(prefix + "d").value;
    var sel = $(prefix + "d");
    sel.innerHTML = "";
    var len = monthLen(jy || 1405, jm || 1);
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
    var parts = window.S.toEnDigits(str).trim().split("/");
    if (parts.length !== 3) return;
    $(prefix + "y").value = parts[0];
    $(prefix + "m").value = String(parseInt(parts[1], 10));
    fillDaySelect(prefix);
    $(prefix + "d").value = String(parseInt(parts[2], 10));
  }

  /* ---------- استان و شهرستان ---------- */
  function loadProvinces(selectedId) {
    return window.S.fetchJSON(API("/provinces")).then(function (provinces) {
      var sel = $("province_id");
      provinces.forEach(function (p) {
        var o = document.createElement("option");
        o.value = p.id; o.textContent = p.name;
        sel.appendChild(o);
      });
      if (selectedId) sel.value = selectedId;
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
    if (firstBox) {
      try { firstBox.scrollIntoView({ behavior: "smooth", block: "center" }); }
      catch (e) { try { firstBox.scrollIntoView(true); } catch (e2) { /* قدیمی */ } }
      var input = firstBox.querySelector("input, select, textarea");
      if (input) { try { input.focus(); } catch (e) { /* قدیمی */ } }
    }
  }

  /* ---------- اعتبارسنجی مرورگر (کنترل اصلی سمت سرور است) ---------- */
  function validateClient() {
    var errors = {};
    if ($("workshop_title").value.trim().length < 2) errors.workshop_title = "عنوان کارگاه را وارد کنید.";
    if ($("professor_name").value.trim().length < 2) errors.professor_name = "نام استاد را وارد کنید.";
    if (!getDateStr("w")) errors.workshop_date = "تاریخ برگزاری را انتخاب کنید.";
    if ($("workshop_location").value.trim().length < 2) errors.workshop_location = "محل برگزاری را وارد کنید.";
    if (!$("province_id").value) errors.province_id = "استان را انتخاب کنید.";
    if (!$("county_id").value) errors.county_id = "شهرستان را انتخاب کنید.";
    if (!getDateStr("j")) errors.survey_date = "تاریخ نظرسنجی را انتخاب کنید.";
    var qids = (boot.questions || []).map(function (q) { return q.id; });
    for (var i = 0; i < qids.length; i++) {
      if (!document.querySelector('input[name="q' + qids[i] + '"]:checked')) {
        errors.answers = "برای همهٔ سؤال‌های ارزیابی یک گزینه (عالی/خوب/متوسط/ضعیف) انتخاب کنید.";
        break;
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
    var info = [];
    document.querySelectorAll('#infoSourceList input[type="checkbox"]').forEach(function (cb) {
      if (cb.checked) info.push(cb.value);
    });
    return {
      form_key: boot.formKey || "workshop",
      province_id: $("province_id").value || null,
      county_id: $("county_id").value || null,
      survey_date: getDateStr("j"),
      criticism: $("criticism").value.trim(),
      extra_data: {
        workshop_title: $("workshop_title").value.trim(),
        professor_name: $("professor_name").value.trim(),
        workshop_date: getDateStr("w"),
        workshop_location: $("workshop_location").value.trim(),
        info_source: info
      },
      answers: answers
    };
  }

  function fillForm(rec) {
    var w = rec.extra_data || {};
    $("workshop_title").value = w.workshop_title || "";
    $("professor_name").value = w.professor_name || "";
    $("workshop_location").value = w.workshop_location || "";
    setDateStr(w.workshop_date || "", "w");
    (w.info_source || []).forEach(function (val) {
      var cb = document.querySelector('#infoSourceList input[value="' + val.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]');
      if (cb) cb.checked = true;
    });
    if (rec.criticism !== undefined && $("criticism")) $("criticism").value = rec.criticism || "";
    loadProvinces(rec.province.id).then(function () {
      return loadCounties(rec.province.id, rec.county.id);
    });
    setDateStr(rec.survey_date_jalali, "j");
    (rec.answers || []).forEach(function (a) {
      var r = document.querySelector('input[name="q' + a.question_id + '"][value="' + a.value + '"]');
      if (!r && a.question_text) {
        var sel = 'tr[data-qtext="' + a.question_text.replace(/\\/g, "\\\\").replace(/"/g, "&quot;") + '"]';
        var row = document.querySelector(sel);
        if (row) r = row.querySelector('input[value="' + a.value + '"]');
      }
      if (r) r.checked = true;
    });
  }

  function loadRecord(id) {
    return window.S.fetchJSON(API("/surveys/" + id)).then(function (rec) {
      if (boot.formKey && rec.form_key && rec.form_key !== boot.formKey) {
        window.location.replace((window.__PREFIX__ || "/app") + "/form/" + rec.form_key + "?id=" + rec.id);
        return;
      }
      fillForm(rec);
      recordId = rec.id;
      $("formTitle").textContent = "ویرایش " + (boot.formTitle || "فرم") + " — رکورد " + window.S.faNum(rec.id);
      $("editBadge").innerHTML = "در حال ویرایش رکورد شماره <bdi>" + rec.id + "</bdi>" +
        (rec.tracking_code ? " — کد پیگیری: <bdi>" + rec.tracking_code + "</bdi>" : "") +
        "؛ پس از ذخیره، تغییرات جایگزین می‌شود.";
      showTrackBanner(rec.tracking_code, true);
    }).catch(function (e) {
      window.S.toast(e.message, "err");
    });
  }

  function showTrackBanner(code, isEdit) {
    if (!code) return;
    var b = $("trackBanner");
    b.innerHTML = (isEdit ? "کد پیگیری این پاسخ: " : "این پاسخ با موفقیت ذخیره شد — کد پیگیری: ") +
      "<bdi>" + code + "</bdi> — این کد در نسخهٔ چاپ/PDF هم درج می‌شود و با مشاهده یا چاپ مجدد تغییر نمی‌کند.";
    b.hidden = false;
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
    $("trackBanner").hidden = true;
    var t = boot.todayJalali || "";
    if (t) setDateStr(t, "j");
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
    btn.disabled = true;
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
      window.S.toast(res.message, "ok");
      $("saveState").textContent = "";
      showTrackBanner(res.tracking_code || (res.record && res.record.tracking_code), !!recordId);
      if (!recordId) {
        window.history.replaceState(null, "", "?id=" + res.id);
        recordId = res.id;
        $("formTitle").textContent = "ویرایش فرم — رکورد " + window.S.faNum(res.id);
        $("editBadge").innerHTML = "رکورد جدید با شناسه <bdi>" + res.id + "</bdi> ذخیره شد؛ می‌توانید ویرایش یا چاپ کنید:";
      }
    }).catch(function (e) {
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

  document.addEventListener("DOMContentLoaded", function () {
    fillYearSelect("j");
    fillMonthSelect("j");
    fillDaySelect("j");
    fillYearSelect("w");
    fillMonthSelect("w");
    fillDaySelect("w");
    var t = boot.todayJalali || "";
    if (t) { setDateStr(t, "j"); setDateStr(t, "w"); }

    loadProvinces().then(function () {
      $("province_id").addEventListener("change", function () {
        loadCounties(this.value || null);
      });
      ["jy", "jm"].forEach(function (id) {
        $(id).addEventListener("change", function () { fillDaySelect("j"); });
      });
      ["wy", "wm"].forEach(function (id) {
        $(id).addEventListener("change", function () { fillDaySelect("w"); });
      });
      $("todayBtn").addEventListener("click", function () { setDateStr(boot.todayJalali, "w"); });
      $("todayBtnJ").addEventListener("click", function () { setDateStr(boot.todayJalali, "j"); });
      $("surveyForm").addEventListener("input", function () { dirty = true; });
      $("surveyForm").addEventListener("change", function () { dirty = true; });
      if (recordId) return loadRecord(recordId);
    }).catch(function (e) {
      window.S.toast(e.message, "err");
    });
  });
})();
