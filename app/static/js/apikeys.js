/* کلیدهای وب‌سرویس — فقط مدیر؛ نسخهٔ 1.17.0: محدودهٔ مجاز (scopes) هر کلید */
(function () {
  var T = document.getElementById("keysTable").querySelector("tbody");
  var banner = document.getElementById("keyBanner");
  var scopeModal = document.getElementById("scopeModal");

  var SCOPE_LABELS = {
    read_surveys: "خواندن فهرست",
    read_details: "جزئیات رکورد",
    create_survey: "ثبت نظرسنجی",
    read_dashboard: "داشبورد",
  };

  // نام سیستم کلیدِ در حال ساخت — خالی یعنی مودال برای ویرایش کلید موجود باز است
  var newKeyName = "";
  var editingKey = null;

  function faDate(iso) {
    if (!iso) return "—";
    return iso.replace("T", " ").slice(0, 16);
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function scopesCell(k) {
    var keys = k.scopes || [];
    if (!keys.length) return "<span class='muted'>همهٔ مجوزها (کلید قدیمی)</span>";
    return keys.map(function (s) {
      return "<span class='permchip'>" + esc(SCOPE_LABELS[s] || s) + "</span>";
    }).join(" ");
  }

  function row(k) {
    var tr = document.createElement("tr");
    tr.innerHTML =
      "<td>" + k.id + "</td>" +
      "<td>" + esc(k.name) + "</td>" +
      "<td dir='ltr'><code>" + esc(k.key_prefix) + "…</code></td>" +
      "<td>" + scopesCell(k) + "</td>" +
      "<td>" + (k.is_active ? "<span class='badge ok'>فعال</span>" : "<span class='badge off'>غیرفعال</span>") + "</td>" +
      "<td>" + faDate(k.last_used_at) + "</td>" +
      "<td class='actions'></td>";
    var act = tr.querySelector(".actions");

    var bScope = document.createElement("button");
    bScope.className = "btn sm";
    bScope.textContent = "محدوده‌ها";
    bScope.title = "تنظیم مجوزهای این کلید — سند ممیزی: هر کلید فقط مجوزهای خودش";
    bScope.onclick = function () { openScopeModal(null, k); };
    act.appendChild(bScope);

    var b = document.createElement("button");
    b.className = "btn sm " + (k.is_active ? "danger" : "primary");
    b.textContent = k.is_active ? "لغو" : "فعال‌سازی";
    b.onclick = function () {
      if (k.is_active && !S.confirmAction("کلید «" + k.name + "\" لغو شود؟ سیستم متصل دیگر نمی‌تواند وب‌سرویس را صدا بزند.")) return;
      S.fetchJSON(S.api("/keys/" + k.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !k.is_active }),
      }).then(load).catch(function (e) { S.toast(e.message, "error"); });
    };
    act.appendChild(b);
    return tr;
  }

  /* ---------- مودال محدودهٔ مجاز ---------- */
  function checkedScopes() {
    var out = [];
    document.querySelectorAll("#scopeChecks input[type=checkbox]").forEach(function (cb) {
      if (cb.checked) out.push(cb.value);
    });
    return out;
  }
  function setCheckedScopes(values) {
    document.querySelectorAll("#scopeChecks input[type=checkbox]").forEach(function (cb) {
      cb.checked = (values || []).indexOf(cb.value) !== -1;
    });
  }
  function openScopeModal(name, existing) {
    newKeyName = name || "";
    editingKey = existing || null;
    document.getElementById("scopeModalTitle").textContent = newKeyName
      ? "محدودهٔ مجاز کلید جدید («" + newKeyName + "»)"
      : (editingKey ? "محدودهٔ مجاز کلید «" + editingKey.name + "»" : "محدودهٔ مجاز کلید");
    setCheckedScopes(editingKey ? (editingKey.scopes || []) : []);
    scopeModal.hidden = false;
  }

  document.getElementById("scopeCancel").onclick = function () {
    scopeModal.hidden = true;
    newKeyName = "";
    editingKey = null;
  };

  document.getElementById("scopeSave").onclick = function () {
    var scopes = checkedScopes();
    if (newKeyName) {
      // کلید تازه با نام و محدودهٔ انتخابی ساخته می‌شود
      S.fetchJSON(S.api("/keys"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: newKeyName, scopes: scopes }),
      }).then(function (d) {
        banner.hidden = false;
        document.getElementById("newKeyValue").textContent = d.key;
        scopeModal.hidden = true;
        newKeyName = "";
        load();
      }).catch(function (e) { S.toast(e.message, "error"); });
      return;
    }
    if (editingKey) {
      S.fetchJSON(S.api("/keys/" + editingKey.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scopes: scopes }),
      }).then(function () {
        scopeModal.hidden = true;
        editingKey = null;
        load();
        S.toast("محدودهٔ کلید ذخیره شد.", "ok");
      }).catch(function (e) { S.toast(e.message, "error"); });
    }
  };

  function load() {
    S.fetchJSON(S.api("/keys")).then(function (rows) {
      T.innerHTML = "";
      rows.forEach(function (k) { T.appendChild(row(k)); });
      if (!rows.length) T.innerHTML = "<tr><td colspan='7' class='empty'>هنوز کلیدی ساخته نشده است.</td></tr>";
    }).catch(function (e) { S.toast(e.message, "error"); });
  }

  document.getElementById("btnNewKey").onclick = function () {
    var name = prompt("نام سیستم متصل (مثلاً: نرم‌افزار مرکزی مشاوره):");
    if (!name || name.trim().length < 2) return;
    // اول محدوده پرسیده می‌شود، بعد کلید با همان محدوده ساخته می‌شود
    openScopeModal(name.trim(), null);
  };

  document.getElementById("copyKeyBtn").onclick = function () {
    var txt = document.getElementById("newKeyValue").textContent;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(function () { S.toast("کلید کپی شد."); });
    } else {
      var ta = document.createElement("textarea");
      ta.value = txt; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); S.toast("کلید کپی شد."); } catch (e) {}
      document.body.removeChild(ta);
    }
  };

  load();
})();
