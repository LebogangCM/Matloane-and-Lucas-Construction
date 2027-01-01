/* ============================================================
   Matloane and Lucas Construction (Pty) Ltd — main.js
   Theme, navigation, forms, content overrides, utilities
   ============================================================ */
(function () {
  "use strict";

  /* ---------- Verified business data (single source of truth) ---------- */
  var COMPANY = {
    name: "Matloane and Lucas Construction (Pty) Ltd",
    phoneDisplay: "073 196 9968",
    phoneIntl: "+27731969968",
    whatsapp: "27731969968",
    whatsappConfirmed: false,
    address: "1 Keats Place, Dassen Road, Bloubosrand, Randburg, 2188, South Africa",
    hours: "Open 24 hours, Monday to Sunday",
    hoursNote: "Our business listing shows 24-hour availability, Monday to Sunday. Hours may differ — please confirm when you contact us.",
    mapsDirections: "https://www.google.com/maps/dir/?api=1&destination=" + encodeURIComponent("1 Keats Place, Dassen Road, Bloubosrand, Randburg, 2188, South Africa"),
    mapsEmbed: "https://maps.google.com/maps?q=" + encodeURIComponent("1 Keats Place, Dassen Road, Bloubosrand, Randburg, 2188, South Africa") + "&t=&z=15&ie=UTF8&iwloc=&output=embed"
  };

  var LS = {
    enquiries: "mlc_enquiries",
    settings: "mlc_settings",
    faqs: "mlc_faqs",
    projects: "mlc_projects",
    serviceDesc: "mlc_service_desc",
    theme: "mlc_theme"
  };

  function $(sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function readLS(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function writeLS(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) { /* storage full/blocked */ }
  }

  /* ---------- Toast notifications ---------- */
  function toast(message, type) {
    var wrap = $(".toast-wrap");
    if (!wrap) return;
    var el = document.createElement("div");
    el.className = "toast " + (type || "");
    el.setAttribute("role", "status");
    el.textContent = message;
    wrap.appendChild(el);
    setTimeout(function () { el.remove(); }, 5200);
  }

  /* ---------- Theme ---------- */
  /* Theme: light is the default for every visitor. The Light/Dark toggle changes it
     and the choice is remembered in this browser. The same default is applied before
     first paint in every page (see build.py) to avoid a flash. */
  function initTheme() {
    function stored() {
      try { var v = localStorage.getItem(LS.theme); return v === "light" || v === "dark" ? v : null; }
      catch (e) { return null; }
    }
    function apply() {
      var t = stored() || "light";
      document.documentElement.setAttribute("data-theme", t);
      $$("[data-theme-set]").forEach(function (btn) {
        btn.setAttribute("aria-pressed", btn.getAttribute("data-theme-set") === t ? "true" : "false");
      });
    }
    apply();
    $$("[data-theme-set]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        try { localStorage.setItem(LS.theme, btn.getAttribute("data-theme-set")); } catch (e) {}
        apply();
      });
    });
  }

  /* ---------- Header / mobile nav ---------- */
  function initNav() {
    var header = $(".site-header");
    var onScroll = function () {
      if (header) header.classList.toggle("scrolled", window.scrollY > 10);
      var top = $("#back-to-top");
      if (top) top.classList.toggle("show", window.scrollY > 600);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    var burger = $("[data-nav-toggle]");
    var panel = $("#mobile-nav");
    var closeBtn = $("[data-nav-close]");
    function setNav(open) {
      if (!panel) return;
      panel.classList.toggle("open", open);
      document.body.classList.toggle("nav-open", open);
      if (burger) burger.setAttribute("aria-expanded", String(open));
      if (open && closeBtn) closeBtn.focus();
    }
    if (burger) burger.addEventListener("click", function () { setNav(true); });
    if (closeBtn) closeBtn.addEventListener("click", function () { setNav(false); });
    if (panel) {
      $$("a", panel).forEach(function (a) { a.addEventListener("click", function () { setNav(false); }); });
      document.addEventListener("keydown", function (e) { if (e.key === "Escape") setNav(false); });
    }

    /* Active link */
    var path = window.location.pathname.split("/").pop() || "index.html";
    $$(".main-nav a").forEach(function (a) {
      var href = a.getAttribute("href") || "";
      if (href === path || (path === "" && href === "index.html")) a.classList.add("active");
    });

    var top = $("#back-to-top");
    if (top) top.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
  }

  /* ---------- Reveal on scroll ---------- */
  function initReveal() {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var els = $$(".reveal");
    if (reduce || !("IntersectionObserver" in window)) {
      els.forEach(function (el) { el.classList.add("visible"); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("visible"); io.unobserve(en.target); }
      });
    }, { threshold: 0.12 });
    els.forEach(function (el) { io.observe(el); });
  }

  /* ---------- Business settings (from the server API) ---------- */
  var publicSettings = null;
  function applySettingsData(s) {
    publicSettings = s;
    var phone = s.phone_display || COMPANY.phoneDisplay;
    var wa = (s.whatsapp_number || "").replace(/\D/g, "");
    var hours = s.hours || COMPANY.hours;
    var hoursNote = s.hours_note || COMPANY.hoursNote;

    $$("[data-setting='phone']").forEach(function (el) { el.textContent = phone; });
    $$("[data-setting='hours']").forEach(function (el) { el.textContent = hours; });
    $$("[data-setting='hours-note']").forEach(function (el) { el.textContent = hoursNote; });
    $$("a[data-setting='tel']").forEach(function (a) { a.setAttribute("href", "tel:+" + phone.replace(/\D/g, "")); });
    /* WhatsApp UI is only shown once availability is confirmed server-side */
    document.body.dataset.whatsapp = s.whatsapp_confirmed ? "on" : "off";
    if (wa) {
      $$("a[data-setting='whatsapp']").forEach(function (a) {
        var base = a.getAttribute("href") || "";
        var q = base.indexOf("?") > -1 ? base.slice(base.indexOf("?")) : "";
        a.setAttribute("href", "https://wa.me/" + wa + q);
      });
    }
    /* Map embeds use the verified address */
    $$("iframe[data-map]").forEach(function (f) { f.setAttribute("src", COMPANY.mapsEmbed); });
    $$("a[data-setting='directions']").forEach(function (a) { a.setAttribute("href", COMPANY.mapsDirections); });
  }
  function applySettings() {
    /* Defaults first (WhatsApp hidden), then refresh from the API */
    applySettingsData({
      phone_display: COMPANY.phoneDisplay, hours: COMPANY.hours,
      hours_note: COMPANY.hoursNote, whatsapp_confirmed: false, whatsapp_number: null
    });
    fetch("api/settings/public", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) { if (s) applySettingsData(s); })
      .catch(function () { /* keep defaults */ });
  }

  /* ---------- Form helpers ---------- */
  function setError(field, msg) {
    var wrap = field.closest(".field");
    if (wrap) {
      wrap.classList.add("has-error");
      var e = $(".error-msg", wrap);
      if (e) e.textContent = msg;
    }
    field.classList.add("invalid");
    field.setAttribute("aria-invalid", "true");
  }
  function clearError(field) {
    var wrap = field.closest(".field");
    if (wrap) wrap.classList.remove("has-error");
    field.classList.remove("invalid");
    field.removeAttribute("aria-invalid");
  }
  function isValidEmail(v) { return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v); }
  function isValidPhone(v) { return /^[+\d][\d\s\-()]{6,}$/.test(v); }

  function setupMathChallenge(form) {
    var a = 2 + Math.floor(Math.random() * 7);
    var b = 2 + Math.floor(Math.random() * 7);
    var q = $("#math-question", form);
    var input = $("#math-answer", form);
    if (q) q.textContent = a + " + " + b + " = ?";
    if (input) input.dataset.answer = String(a + b);
  }

  function validateForm(form, rules) {
    var ok = true;
    rules.forEach(function (rule) {
      var field = rule.field;
      var val = (field.value || "").trim();
      clearError(field);
      if (rule.required && !val) { setError(field, rule.label + " is required."); ok = false; return; }
      if (val && rule.type === "email" && !isValidEmail(val)) { setError(field, "Please enter a valid email address."); ok = false; return; }
      if (val && rule.type === "phone" && !isValidPhone(val)) { setError(field, "Please enter a valid contact number."); ok = false; return; }
      if (val && rule.min && val.length < rule.min) { setError(field, rule.label + " must be at least " + rule.min + " characters."); ok = false; }
    });
    /* Honeypot */
    var hp = $("[name='company_website']", form);
    if (hp && hp.value) ok = false;
    /* Math challenge */
    var math = $("#math-answer", form);
    if (math && math.value.trim() !== math.dataset.answer) {
      setError(math, "Incorrect answer. Please try again.");
      ok = false;
    }
    return ok;
  }

  function saveEnquiry(type, data) {
    var list = readLS(LS.enquiries, []);
    var entry = {
      id: "ENQ-" + Date.now().toString(36).toUpperCase(),
      type: type,
      status: "New",
      date: new Date().toISOString(),
      data: data
    };
    /* Duplicate guard: same payload within 60 seconds */
    var sig = JSON.stringify(data);
    var dup = list.some(function (e) {
      return JSON.stringify(e.data) === sig && (Date.now() - new Date(e.date).getTime()) < 60000;
    });
    if (dup) return { duplicate: true, entry: entry };
    list.unshift(entry);
    writeLS(LS.enquiries, list);
    return { duplicate: false, entry: entry };
  }

  function whatsappLink(message) {
    var wa = (publicSettings && publicSettings.whatsapp_number) || COMPANY.whatsapp;
    return "https://wa.me/" + String(wa).replace(/\D/g, "") + "?text=" + encodeURIComponent(message);
  }

  function handleForm(formId, type, rules, buildMessage) {
    var form = document.getElementById(formId);
    if (!form) return;
    setupMathChallenge(form);
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (form.dataset.submitting === "1") return;
      if (!validateForm(form, rules)) {
        toast("Please correct the highlighted fields and try again.", "error");
        var firstInvalid = $(".invalid", form);
        if (firstInvalid) firstInvalid.focus();
        return;
      }
      form.dataset.submitting = "1";
      var btn = $("button[type='submit']", form);
      var original = btn ? btn.textContent : "";
      if (btn) { btn.disabled = true; btn.textContent = "Sending…"; }

      /* Build multipart payload (fields + attachments) for the server API */
      var data = {};
      var fd = new FormData();
      $$("input, select, textarea", form).forEach(function (f) {
        if (!f.name || f.name === "company_website" || f.type === "file") return;
        var v = (f.value || "").trim();
        data[f.name] = v;
        fd.append(f.name, v);
      });
      fd.append("type", type);
      if (data.subject && data.message) {
        fd.set("message", "Subject: " + data.subject + "\n\n" + data.message);
      }
      $$("input[type='file']", form).forEach(function (f) {
        Array.prototype.forEach.call(f.files || [], function (file) {
          fd.append("attachments", file);
        });
      });

      fetch("api/enquiries", { method: "POST", body: fd, credentials: "same-origin" })
        .then(function (r) {
          return r.json().then(function (j) { return { ok: r.ok, status: r.status, body: j }; });
        })
        .then(function (res) {
          var success = $("#" + formId + "-success");
          if (res.ok) {
            if (success) {
              success.classList.add("show");
              var waBtn = $(".wa-handoff", success);
              if (waBtn && publicSettings && publicSettings.whatsapp_confirmed) {
                waBtn.setAttribute("href", whatsappLink(buildMessage(data)));
              }
              success.scrollIntoView({ behavior: "smooth", block: "center" });
            }
            toast(res.body.duplicate
              ? "This enquiry looks like a duplicate of one just sent — no new submission was saved."
              : "Thank you. Your enquiry has been received.", res.body.duplicate ? "error" : "success");
            form.reset();
            setupMathChallenge(form);
          } else {
            toast(res.body.error || "Something went wrong. Please try again or call us.", "error");
          }
          if (btn) { btn.disabled = false; btn.textContent = original; }
          form.dataset.submitting = "";
        })
        .catch(function () {
          toast("We could not reach the server. Please check your connection or call us on " + COMPANY.phoneDisplay + ".", "error");
          if (btn) { btn.disabled = false; btn.textContent = original; }
          form.dataset.submitting = "";
        });
    });

    /* Live error clearing */
    $$("input, select, textarea", form).forEach(function (f) {
      f.addEventListener("input", function () { clearError(f); });
    });
  }

  /* File input validation (quote form) */
  function initFileValidation() {
    var input = $("#attachments");
    if (!input) return;
    var allowed = ["image/jpeg", "image/png", "image/webp", "application/pdf"];
    var maxSize = 5 * 1024 * 1024; /* 5 MB */
    input.addEventListener("change", function () {
      var files = Array.prototype.slice.call(input.files || []);
      for (var i = 0; i < files.length; i++) {
        if (allowed.indexOf(files[i].type) === -1) {
          setError(input, "Only JPG, PNG, WebP or PDF files are allowed.");
          input.value = "";
          return;
        }
        if (files[i].size > maxSize) {
          setError(input, "Each file must be 5 MB or smaller.");
          input.value = "";
          return;
        }
      }
      clearError(input);
    });
  }

  /* ---------- Init ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    initTheme();
    initNav();
    initReveal();
    applySettings();
    initFileValidation();

    var year = $("#year");
    if (year) year.textContent = String(new Date().getFullYear());

    /* Contact form */
    var contactForm = $("#contact-form");
    if (contactForm) {
      handleForm("contact-form", "Contact enquiry", [
        { field: $("#cf-name"), label: "Name", required: true },
        { field: $("#cf-phone"), label: "Contact number", required: true, type: "phone" },
        { field: $("#cf-email"), label: "Email address", type: "email" },
        { field: $("#cf-subject"), label: "Subject", required: true },
        { field: $("#cf-message"), label: "Message", required: true, min: 10 }
      ], function (d) {
        return "Hello Matloane and Lucas Construction, my name is " + d.name + ". " + d.message + " (Contact: " + d.phone + (d.email ? ", Email: " + d.email : "") + ")";
      });
    }

    /* Quote form */
    var quoteForm = $("#quote-form");
    if (quoteForm) {
      handleForm("quote-form", "Quotation request", [
        { field: $("#qf-name"), label: "Full name", required: true },
        { field: $("#qf-phone"), label: "Contact number", required: true, type: "phone" },
        { field: $("#qf-email"), label: "Email address", type: "email" },
        { field: $("#qf-type"), label: "Project type", required: true },
        { field: $("#qf-location"), label: "Project location", required: true },
        { field: $("#qf-description"), label: "Description of work required", required: true, min: 20 }
      ], function (d) {
        return "Hello Matloane and Lucas Construction, I would like to request a quotation. Name: " + d.name + ". Project type: " + d.type + ". Location: " + d.location + ". Details: " + d.description + ". Contact: " + d.phone + (d.email ? ", Email: " + d.email : "");
      });
    }
  });

  /* Expose for other scripts */
  window.MLC = {
    COMPANY: COMPANY, toast: toast, esc: esc,
    getSettings: function () { return publicSettings; }
  };
})();
