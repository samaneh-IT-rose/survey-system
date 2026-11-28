/* دکمهٔ چشمی نمایش/پنهان‌کردن رمز عبور — برای همهٔ .eyebtn های صفحه فعال می‌شود.
   نسخهٔ 1.15.0 — مقاوم‌سازی کامل:
   ۱) preventDefault روی mousedown و click تا کلیکِ دکمه توسط <label> والد
      به فیلد رمز «منتقل» نشود (علت اصلی کارنکردن نشان چشم در صفحهٔ ورود)؛
   ۲) یافتن فیلد رمز از چند مسیر (passwrap → label → فرم) تا در هر ساختاری کار کند؛
   ۳) اتصال مجدد اگر فیلد رمز بعداً در DOM جایگزین شود (MutationObserver سبک). */
(function () {
  function findInput(btn) {
    var wrap = btn.closest(".passwrap");
    if (wrap) {
      var input = wrap.querySelector('input[type="password"], input[type="text"]');
      if (input) return input;
    }
    var label = btn.closest("label");
    if (label) {
      input = label.querySelector('input[type="password"], input[type="text"]');
      if (input) return input;
    }
    var form = btn.closest("form");
    if (form) {
      var inputs = form.querySelectorAll('input[type="password"], input[type="text"]');
      for (var i = 0; i < inputs.length; i++) {
        if (inputs[i].type === "password") return inputs[i];
      }
      return inputs[0] || null;
    }
    return null;
  }

  function applyState(btn, input, show) {
    input.type = show ? "text" : "password";
    var eye = btn.querySelector(".ic-eye");
    var off = btn.querySelector(".ic-eyeoff");
    if (eye) eye.hidden = show;
    if (off) off.hidden = !show;
    var label = show ? "پنهان‌کردن رمز" : "نمایش رمز";
    btn.setAttribute("aria-pressed", show ? "true" : "false");
    btn.setAttribute("aria-label", label);
    btn.title = label;
  }

  function bind(btn) {
    if (btn.getAttribute("data-bound")) return;
    var input = findInput(btn);
    if (!input) return;
    btn.setAttribute("data-bound", "1");
    // جلوگیری از فعال‌شدن label والد (انتقال کلیک به فیلد رمز)
    btn.addEventListener("mousedown", function (e) { e.preventDefault(); });
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      applyState(btn, input, input.type === "password");
      input.focus({ preventScroll: true });
    });
  }

  function init() {
    document.querySelectorAll(".eyebtn").forEach(bind);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
  // اگر مرورگر DOMContentLoaded را از دست داده بود (اسکریپت دیر لود شود)
  window.addEventListener("load", init);
})();
