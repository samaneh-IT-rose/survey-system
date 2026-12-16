/* ابزارهای مشترک: پول‌فیل مرورگرهای قدیمی، توست، تبدیل ارقام، ناوبری فعال
   نسخهٔ 1.17.0: همهٔ کدها بدون async/await نوشته شده تا روی مرورگرهای قدیمیِ
   رایانه‌های اداری هم اجرا شود (شکایت «با گوشی وارد می‌شوم ولی با PC نه»؛
   مرورگر قدیمی کل این فایل را ناکار می‌کرد و هیچ صفحه‌ای کار نمی‌کرد). */
(function () {
  "use strict";

  /* ---------- پول‌فیل مرورگرهای قدیمی ---------- */
  // String.prototype.padStart — کروم قدیمی (۵۷-) ندارد
  if (!String.prototype.padStart) {
    String.prototype.padStart = function (targetLength, padString) {
      targetLength = targetLength >> 0;
      padString = String(typeof padString !== "undefined" ? padString : " ");
      if (this.length >= targetLength) return String(this);
      targetLength = targetLength - this.length;
      if (targetLength > padString.length) {
        padString += new Array(Math.ceil(targetLength / padString.length) + 1).join(padString);
      }
      return padString.slice(0, targetLength) + String(this);
    };
  }
  // Object.assign — کروم خیلی قدیمی ندارد
  if (typeof Object.assign !== "function") {
    Object.assign = function (target) {
      if (target == null) throw new TypeError("Cannot convert undefined or null to object");
      var to = Object(target);
      for (var i = 1; i < arguments.length; i++) {
        var src = arguments[i];
        if (src == null) continue;
        for (var key in src) { if (Object.prototype.hasOwnProperty.call(src, key)) to[key] = src[key]; }
      }
      return to;
    };
  }
  // Object.values — داشبورد برای resize نمودارها استفاده می‌کند
  if (typeof Object.values !== "function") {
    Object.values = function (obj) {
      var out = [];
      for (var k in obj) { if (Object.prototype.hasOwnProperty.call(obj, k)) out.push(obj[k]); }
      return out;
    };
  }
  // fetch با XMLHttpRequest — مرورگرهای خیلی قدیمی fetch ندارند؛ همین بود که
  // همهٔ صفحه‌ها روی PC اداری بی‌اثر می‌شد. همین پیاده‌سازی سبک برای همهٔ
  // کاربردهای این سامانه (GET/POST JSON/FormData ساده) کافی است.
  if (typeof window.fetch !== "function") {
    window.fetch = function (url, options) {
      options = options || {};
      return new Promise(function (resolve, reject) {
        var xhr = new XMLHttpRequest();
        xhr.open(options.method || "GET", url, true);
        xhr.timeout = 60000;
        xhr.onload = function () {
          resolve({
            ok: xhr.status >= 200 && xhr.status < 300,
            status: xhr.status,
            statusText: xhr.statusText,
            text: function () { return Promise.resolve(xhr.responseText); },
            json: function () {
              return new Promise(function (res2, rej2) {
                try { res2(JSON.parse(xhr.responseText)); } catch (e) { rej2(e); }
              });
            },
          });
        };
        xhr.onerror = function () { reject(new TypeError("Network request failed")); };
        xhr.ontimeout = function () { reject(new TypeError("Request timed out")); };
        if (options.headers) {
          for (var h in options.headers) {
            if (Object.prototype.hasOwnProperty.call(options.headers, h)) {
              try { xhr.setRequestHeader(h, options.headers[h]); } catch (e) { /* هدر ممنوع */ }
            }
          }
        }
        xhr.send(typeof options.body === "undefined" ? null : options.body);
      });
    };
  }

  window.S = window.S || {};

  // تبدیل ارقام فارسی/عربی به انگلیسی (برای کد ملی، تلفن و تاریخ)
  S.toEnDigits = function (s) {
    if (typeof s !== "string") return "";
    return s.replace(/[۰-۹٠-٩]/g, function (d) {
      return "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩".indexOf(d) % 10 + "";
    });
  };

  /* الگوریتم اعتبارسنجی کد ملی — نسخه اصلاح‌شده
     ایرادهای نسخه قدیمی که در این نسخه رفع شده است:
     1) «return true» انتهای تابع هرگز اجرا نمی‌شد (کد مرده)
     2) کدهایی با همه ارقام یکسان (مثل 1111111111) به‌اشتباه معتبر شمرده می‌شدند
     3) ورودی غیررقمی کنترل نمی‌شد (حروف وارد محاسبه می‌شد)
     4) برای ورودی بیشتر از ۱۰ رقم، substr طول اشتباه برمی‌گرداند
     5) ارقام فارسی/عربی پشتیبانی نمی‌شد
  */
  S.checkCodeMeli = function (input) {
    // ۱) یکسان‌سازی ارقام فارسی/عربی به انگلیسی و حذف فاصله‌های ابتدا و انتها
    var code = S.toEnDigits(String(input == null ? "" : input)).trim();
    // ۲) فقط رقم مجاز است؛ طول مجاز ۸ تا ۱۰ رقم (صفر ابتدایی ممکن است حذف شده باشد)
    if (!/^[0-9]{8,10}$/.test(code)) return false;
    // ۳) تکمیل صفرهای ابتدایی تا ۱۰ رقم (جایگزین مطمئن برای substr)
    while (code.length < 10) code = "0" + code;
    // ۴) همه ارقام یکسان (مثل 0000000000 و 1111111111) هرگز معتبر نیستند
    if (/^([0-9])\1{9}$/.test(code)) return false;
    // ۵) محاسبه رقم کنترل: وزن ۱۰ تا ۲ برای نه رقم اول
    var sum = 0;
    for (var i = 0; i < 9; i++) {
      sum += parseInt(code.charAt(i), 10) * (10 - i);
    }
    var remainder = sum % 11;
    var check = parseInt(code.charAt(9), 10);
    // ۶) باقیمانده کمتر از ۲: رقم کنترل باید همان باقیمانده باشد؛ وگرنه ۱۱ منهای باقیمانده
    return remainder < 2 ? check === remainder : check === 11 - remainder;
  };

  S.faNum = function (n, pad) {
    var s = String(n);
    if (pad) s = s.padStart(pad, "0");
    return s.replace(/[0-9]/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[+d]; });
  };

  S.toast = function (msg, kind) {
    var area = document.getElementById("toastArea");
    if (!area) return;
    var el = document.createElement("div");
    el.className = "toast " + (kind || "");
    el.textContent = msg;
    area.appendChild(el);
    setTimeout(function () { el.remove(); }, 4200);
  };

  /* پاسخ JSON با کنترل خطا — بدون async/await (سازگار با مرورگرهای قدیمی) */
  S.fetchJSON = function (url, options) {
    return window.fetch(url, options).then(function (res) {
      return res.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (e) { /* پاسخ غیر JSON */ }
        if (!res.ok) {
          var message = (data && data.detail && data.detail.message) || "خطا در ارتباط با سرور";
          var errors = (data && data.detail && data.detail.errors) || null;
          var err = new Error(message);
          err.errors = errors;
          err.status = res.status;
          throw err;
        }
        return data;
      });
    });
  };

  // نشانی پایهٔ سامانه (بدون مسیر API) — برای مسیرهای غیر API مثل /viewas (1.20.0)
  S.apiPrefix = function () {
    return window.__PREFIX__ || "/app";
  };
  S.api = function (path) {
    return (window.__PREFIX__ || "/app") + "/api" + path;
  };

  S.confirmAction = function (msg) {
    return window.confirm(msg);
  };

  // هایلایت لینک فعال ناوبری — شامل دکمهٔ منوی بازشو فرم‌ها
  // data-page روی یک عنصر داخل قالب است (مثل <div data-page="form">)، نه روی body
  document.addEventListener("DOMContentLoaded", function () {
    var holder = document.querySelector("[data-page]");
    var page = holder ? holder.getAttribute("data-page") : "";
    if (!page) return;
    document.querySelectorAll(".mainnav [data-nav]").forEach(function (el) {
      if (el.getAttribute("data-nav") === page) el.classList.add("active");
    });
  });

  // منوی بازشو «فرم‌های نظرسنجی» — با کلیک باز/بسته می‌شود؛
  // با کلیک بیرون منو یا کلید Escape بسته می‌شود (روی لمسی کار می‌کند، روی دسکتاپ هم شناور با ماوس باز می‌شود)
  document.addEventListener("DOMContentLoaded", function () {
    var drop = document.getElementById("navFormsDrop");
    if (!drop) return;
    var btn = drop.querySelector(".navdrop-btn");
    function setOpen(open) {
      drop.classList.toggle("open", open);
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    }
    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      setOpen(!drop.classList.contains("open"));
    });
    document.addEventListener("click", function (e) {
      if (!drop.contains(e.target)) setOpen(false);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") setOpen(false);
    });
  });
})();
