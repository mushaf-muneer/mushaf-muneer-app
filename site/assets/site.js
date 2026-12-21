/* ==========================================================================
   قرآن كريم — site behaviour
   The download link lives in ONE place: DOWNLOAD.url below.
   Fill it when the APK has a real, working URL; the button appears by itself.
   ========================================================================== */
(function () {
  /* ---- download call to action ---------------------------------------
     The release is described in ONE place: /version.json.
     While that file is absent, every download button reads "قريبًا" and is
     disabled, so nothing on this page can ever point at a dead link.
     ------------------------------------------------------------------ */
  var actions = document.getElementById("dl-actions");
  var status  = document.getElementById("dl-status");
  var ctas    = document.querySelectorAll("[data-dl]");

  function humanSize(bytes) {
    var b = Number(bytes) || 0;
    if (!b) return "";
    var mb = b / 1048576;
    return (mb >= 10 ? String(Math.round(mb)) : mb.toFixed(1)) + " ميجا";
  }
  function humanDate(iso) {
    if (!iso) return "";
    var d = new Date(iso + "T00:00:00");
    if (isNaN(d)) return "";
    try {
      return new Intl.DateTimeFormat("ar-EG-u-nu-latn", { day: "numeric", month: "long", year: "numeric" }).format(d);
    } catch (e) { return iso; }
  }
  /* أي مكان في أي صفحة بيوري رقم النسخة بيتملى من هنا — مفيش رقم مكتوب بالإيد في HTML */
  function fillVersionSpans(rel) {
    if (!rel) return;
    var q = function (sel) { return document.querySelectorAll(sel); };
    var i;
    for (i = 0; i < q("[data-rel-version]").length; i++) q("[data-rel-version]")[i].textContent = rel.version || "—";
    for (i = 0; i < q("[data-rel-code]").length; i++) q("[data-rel-code]")[i].textContent = (rel.versionCode != null ? rel.versionCode : "—");
    for (i = 0; i < q("[data-rel-date]").length; i++) q("[data-rel-date]")[i].textContent = humanDate(rel.date) || "—";
  }

  /* رقم النسخة في الصفحة (الهيرو) — من نفس ملف الإصدار، مش مكتوب بالإيد */
  function fillEyebrow(rel) {
    fillVersionSpans(rel);
    var el = document.getElementById("rel-eyebrow");
    if (!el || !rel) return;
    var bits = [];
    if (rel.version) bits.push("الإصدار " + rel.version);
    var dt = humanDate(rel.date);
    if (dt) bits.push(dt);
    el.textContent = bits.length ? bits.join(" · ") : "أحدث إصدار";
  }

  /* تاريخ آخر تحديث للموقع — من /build.json اللي بيتولّد وقت النشر */
  fetch("/build.json", { cache: "no-store" })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (b) {
      if (!b || !b.built_at) return;
      var d = new Date(b.built_at);
      if (isNaN(d)) return;
      var txt;
      try {
        txt = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { day: "numeric", month: "long", year: "numeric", timeZone: "Africa/Cairo" }).format(d);
      } catch (e) { txt = String(b.built_at).slice(0, 10); }
      var el = document.getElementById("site-updated");
      if (el) el.textContent = txt;
      var all = document.querySelectorAll("[data-build-date]");
      for (var i = 0; i < all.length; i++) all[i].textContent = txt;
    })
    .catch(function () {});

  function renderRelease(rel) {
    var url = rel && typeof rel.url === "string" ? rel.url.trim() : "";
    var live = /^https:\/\//i.test(url);
    fillEyebrow(rel);

    for (var i = 0; i < ctas.length; i++) {
      var el = ctas[i], label = el.querySelector(".btn__label");
      if (live) {
        el.setAttribute("href", url);
        el.removeAttribute("aria-disabled");
        el.removeAttribute("tabindex");
        if (label) label.textContent = "نزّل التطبيق";
      } else {
        el.setAttribute("href", "#download");
        el.setAttribute("aria-disabled", "true");
        el.setAttribute("tabindex", "-1");
        if (label) label.textContent = "قريبًا";
      }
    }

    if (actions) {
      if (live) {
        var bits = [];
        if (rel.version) bits.push("الإصدار " + rel.version);
        var sz = humanSize(rel.size);
        if (sz) bits.push(sz);
        var dt = humanDate(rel.date);
        if (dt) bits.push(dt);
        actions.innerHTML =
          '<a class="btn btn--primary" href="' + url + '" rel="noopener">' +
          '<svg aria-hidden="true"><use href="#i-download"/></svg>نزّل التطبيق</a>' +
          '<p class="dl-meta">' +
            (bits.length ? bits.join(" · ") + ' · ' : '') +
            '<a href="/sources">المصادر والتراخيص</a>' +
          '</p>';
        if (status) status.innerHTML = '<svg aria-hidden="true"><use href="#i-check"/></svg> متاح للتحميل';
        var copy = document.getElementById("dl-copy");
        if (copy) {
          copy.textContent = "النسخة " + (rel.version || "") + " جاهزة للتحميل. حمّل الملف من هنا مباشرة، " +
            "والموقع ده هو المكان الرسمي الوحيد للتحميل.";
        }
      } else {
        actions.innerHTML =
          '<span class="btn btn--primary" aria-disabled="true">بتتجهّز</span>' +
          '<p class="dl-meta"><a href="' + RELEASES + '" rel="noopener">نزّل آخر إصدار متاح من صفحة الإصدارات</a> · ' +
          '<a href="/sources">المصادر والتراخيص</a></p>';
        if (status) status.innerHTML = '<svg aria-hidden="true"><use href="#i-clock"/></svg> النسخة الجديدة بتتجهّز';
        var copy2 = document.getElementById("dl-copy");
        if (copy2) {
          copy2.textContent = (rel && rel.version ? ("النسخة " + rel.version + " بتتجهّز. ") : "النسخة الجديدة بتتجهّز. ") +
            "أول ما الملف يترفع، الزرار بيتفعّل لوحده بنفس اللحظة. لحد ساعتها آخر إصدار متاح على صفحة الإصدارات.";
        }
      }
    }
  }

  /* حالة التحميل: ما نقولش "قريبًا" قبل ما نعرف — النسخة موجودة فعلاً */
  function renderLoading() {
    if (!actions) return;
    actions.innerHTML =
      '<span class="btn btn--primary" aria-disabled="true">بيتجهّز…</span>' +
      '<p class="dl-meta">بنجيب بيانات آخر إصدار…</p>';
    if (status) status.innerHTML = '<svg aria-hidden="true"><use href="#i-clock"/></svg> بيتحمّل';
  }
  /* لو version.json نفسه فشل: نسيب طريق واضح بدل ما الصفحة تبان مكسورة */
  var RELEASES = "https://github.com/mushaf-muneer/mushaf-muneer-app/releases/latest";
  function renderUnavailable() {
    for (var i = 0; i < ctas.length; i++) {
      var el = ctas[i];
      el.setAttribute("href", RELEASES);
      el.removeAttribute("aria-disabled");
      el.removeAttribute("tabindex");
      var label = el.querySelector(".btn__label");
      if (label) label.textContent = "افتح صفحة التحميل";
    }
    if (!actions) return;
    actions.innerHTML =
      '<a class="btn btn--primary" href="' + RELEASES + '" rel="noopener">' +
      '<svg aria-hidden="true"><use href="#i-download"/></svg>افتح صفحة التحميل</a>' +
      '<p class="dl-meta">تعذّر تحميل بيانات آخر إصدار من الموقع · ' +
      '<a href="/sources">المصادر والتراخيص</a></p>';
    if (status) status.innerHTML = '<svg aria-hidden="true"><use href="#i-clock"/></svg> بيانات الإصدار مش متاحة دلوقتي';
    var copy = document.getElementById("dl-copy");
    if (copy) copy.textContent = "زرار التحميل بيودّي على صفحة الإصدارات الرسمية. جرّب تحديث الصفحة لو الزرار مش شغال.";
  }

  renderLoading();
  fetch("/version.json", { cache: "no-store" })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (rel) { if (rel && rel.version) renderRelease(rel); else renderUnavailable(); })
    .catch(function () { renderUnavailable(); });

  /* ---- PWA: service worker + install button -------------------------- */
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }
  var pwaBtn = document.getElementById("pwa-install");
  var pwaNote = document.getElementById("pwa-note");
  var pwaPrompt = null;
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    pwaPrompt = e;
    if (pwaNote) pwaNote.textContent = "المتصفح جاهز — دوس «ثبّت الموقع».";
  });
  if (pwaBtn) {
    pwaBtn.addEventListener("click", function () {
      if (pwaPrompt) {
        pwaPrompt.prompt();
        pwaPrompt.userChoice.then(function () {
          pwaPrompt = null;
          if (pwaNote) pwaNote.textContent = "اتنفذ طلب التثبيت.";
        });
      } else if (pwaNote) {
        pwaNote.textContent = "المتصفح ده مش بيعرض التثبيت المباشر — افتح «خطوات التثبيت لكل جهاز».";
      }
    });
  }

  /* ---- عدّاد ضغطات التحميل (مش عدّاد تحميلات مكتملة) ------------------ */
  var COUNT_URL = "https://firestore.googleapis.com/v1/projects/mushaf-muneer/databases/(default)/documents:commit";
  function countDownloadClick() {
    var body = { writes: [{ transform: {
      document: "projects/mushaf-muneer/databases/(default)/documents/downloads/current",
      fieldTransforms: [{ fieldPath: "count", increment: { integerValue: "1" } }]
    } }] };
    try {
      fetch(COUNT_URL, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), keepalive: true })
        .catch(function () {});
    } catch (e) {}
  }
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest("[data-dl], #dl-actions a[href^='https://']") : null;
    if (a) countDownloadClick();
  }, true);

  /* ---- sticky header shadow ----------------------------------------- */
  var header = document.querySelector(".header");
  if (header) {
    var onScroll = function () {
      header.classList.toggle("is-stuck", window.scrollY > 8);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* ---- reveal on scroll --------------------------------------------- */
  var items = document.querySelectorAll(".reveal");
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!("IntersectionObserver" in window) || reduce) {
    items.forEach(function (el) { el.classList.add("is-in"); });
    return;
  }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-in");
        io.unobserve(entry.target);
      }
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.06 });
  items.forEach(function (el) { io.observe(el); });
})();

/* ---- عدّاد زيارات مجمّع: مفيش كوكيز، مفيش بيانات شخصية، مفيش طرف تالت ----
   كل عدّاد مستند مستقل: site_events/{date}__{dimension}__{key} وفيه رقم واحد n.
   معرّف الجلسة في sessionStorage (بيتمسح مع التاب)، والزيادة مرة واحدة لكل جلسة. */
(function () {
  try {
    if (navigator.doNotTrack === "1") return;
    var API = "https://firestore.googleapis.com/v1/projects/mushaf-muneer/databases/(default)/documents";
    var d = new Date();
    var day = d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
    var fresh = false;
    try {
      if (!sessionStorage.getItem("mm_sid")) {
        sessionStorage.setItem("mm_sid", Math.random().toString(36).slice(2, 12) + Date.now().toString(36));
        fresh = true;
      }
    } catch (e) { fresh = true; }

    function bump(dim, key) {
      var safe = String(key).replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 40);
      var id = day + "__" + dim + "__" + safe;
      var body = {
        writes: [{
          transform: {
            document: "projects/mushaf-muneer/databases/(default)/documents/site_events/" + id,
            fieldTransforms: [{ fieldPath: "n", increment: { integerValue: "1" } }]
          }
        }]
      };
      fetch(API + ":commit", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
        keepalive: true
      }).catch(function () {});
    }

    function device() {
      var w = window.innerWidth || 1024;
      return w < 760 ? "mobile" : (w < 1200 ? "tablet" : "desktop");
    }

    function source() {
      try {
        var ref = document.referrer || "";
        if (!ref) return "direct";
        var h = new URL(ref).hostname.replace(/^www\./, "");
        if (/t\.me|telegram/.test(h)) return "telegram";
        if (/google\./.test(h)) return "google";
        if (/bing\.|duckduckgo\.|yahoo\./.test(h)) return "search";
        if (/facebook|instagram|whatsapp|twitter|x\.com|tiktok/.test(h)) return "social";
        if (h === location.hostname) return "internal";
        return h.slice(0, 40);
      } catch (e) { return "direct"; }
    }

    function page() {
      var p = location.pathname.replace(/\/+$/, "") || "/";
      return p === "/" ? "home" : p.replace(/^\//, "").slice(0, 40);
    }

    if (fresh) { bump("visit", "all"); bump("src", source()); bump("dev", device()); }
    bump("page", page());
    window.addEventListener("click", function (ev) {
      var t = ev.target && ev.target.closest ? ev.target.closest("[data-dl]") : null;
      if (!t) return;
      if (t.getAttribute("data-counted") === "1") return;
      t.setAttribute("data-counted", "1");
      bump("dl", "click");
    }, { passive: true });
  } catch (e) {}
})();
