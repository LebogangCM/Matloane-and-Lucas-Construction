/* ============================================================
   Matloane and Lucas Construction (Pty) Ltd — admin.js
   Admin panel client. All data and authentication go through the
   server API (/api/...). No credentials or business data are stored
   in the browser. Authorisation is enforced by the server; this file
   only hides controls the signed-in role cannot use.
   ============================================================ */
(function () {
  "use strict";

  var API = "api/";
  var state = { user: null, perms: [], enquiries: [], services: [], faqs: [], projects: [], settings: null };
  var currentEnquiryId = null;

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function can(p) { return state.perms.indexOf(p) > -1; }
  function toast(msg, type) { if (window.MLC && MLC.toast) MLC.toast(msg, type || "success"); }
  function fmtDate(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    return isNaN(d) ? esc(iso) : d.toLocaleString("en-ZA", { dateStyle: "medium", timeStyle: "short" });
  }
  function csrfToken() {
    var m = document.cookie.match(/(?:^|;\s*)mlc_csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  /* ---------- API helper ---------- */
  function api(method, path, body) {
    var opts = { method: method, credentials: "same-origin", headers: {} };
    if (method !== "GET" && method !== "HEAD") opts.headers["X-CSRF-Token"] = csrfToken();
    if (body instanceof FormData) {
      opts.body = body;
    } else if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(API + path, opts).then(function (r) {
      var ct = r.headers.get("Content-Type") || "";
      var parse = ct.indexOf("application/json") > -1 ? r.json() : Promise.resolve({});
      return parse.then(function (j) {
        if (!r.ok) {
          var err = new Error(j.error || ("Request failed (" + r.status + ")"));
          err.status = r.status;
          err.code = j.code;
          throw err;
        }
        return j;
      });
    });
  }

  /* ---------- Views ---------- */
  function showLogin() {
    $("#login-view").style.display = "";
    $("#admin-view").style.display = "none";
  }
  function showAdmin() {
    $("#login-view").style.display = "none";
    $("#admin-view").style.display = "";
    $("#admin-user-label").textContent = state.user.username;
    var roleLabel = { owner: "Owner", admin: "Administrator", manager: "Manager", enquiry_staff: "Enquiry staff" };
    $("#admin-view .side-foot").innerHTML =
      'Signed in as <strong id="admin-user-label">' + esc(state.user.username) + "</strong> (" +
      esc(roleLabel[state.user.role] || state.user.role) + ')<br>' +
      '<button type="button" id="logout-btn" style="background:none;border:none;color:var(--brand);font-weight:700;padding:.4rem 0;cursor:pointer">Sign out</button>';
    $("#logout-btn").addEventListener("click", logout);
    // Hide tabs the role cannot use
    var tabPerm = { account: "", enquiries: "enquiries:read", projects: "content:read", faqs: "content:read",
                    services: "content:read", settings: "settings:read", audit: "audit:read" };
    $$("[data-admin-tab]").forEach(function (b) {
      var need = tabPerm[b.dataset.adminTab];
      b.style.display = !need || can(need) ? "" : "none";
    });
    showTab("dashboard");
  }

  function showTab(name) {
    $$("[data-admin-tab]").forEach(function (b) { b.classList.toggle("active", b.dataset.adminTab === name); });
    $$("#admin-view main > section").forEach(function (s) {
      s.style.display = s.id === "tab-" + name ? "" : "none";
    });
    var loaders = {
      dashboard: loadEnquiries, enquiries: loadEnquiries, projects: loadProjects,
      faqs: loadFaqs, services: loadServices, settings: loadSettings, audit: loadAudit,
      account: loadAccount
    };
    if (loaders[name]) loaders[name]();
  }

  /* ---------- Authentication ---------- */
  function setLoginError(msg) {
    var e = $("#login-error");
    e.textContent = msg || "";
    e.style.display = msg ? "" : "none";
  }

  function initLogin() {
    var form = $("#login-form");
    // MFA step (hidden until the server asks for it)
    var mfaForm = document.createElement("form");
    mfaForm.id = "mfa-form";
    mfaForm.noValidate = true;
    mfaForm.style.display = "none";
    mfaForm.innerHTML =
      '<div class="field"><label for="mfa-code">Authenticator code</label>' +
      '<input type="text" id="mfa-code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required>' +
      '<span class="hint">Enter the 6-digit code from your authenticator app.</span></div>' +
      '<button class="btn btn-primary btn-block mt-2" type="submit">Verify</button>';
    form.parentNode.insertBefore(mfaForm, form.nextSibling);
    var pendingChallenge = null;

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      setLoginError("");
      var u = $("#login-username").value.trim();
      var p = $("#login-password").value;
      if (!u || !p) { setLoginError("Please enter your username and password."); return; }
      api("POST", "auth/login", { username: u, password: p }).then(function (res) {
        if (res.mfa_required) {
          pendingChallenge = res.challenge;
          form.style.display = "none";
          mfaForm.style.display = "";
          $("#mfa-code").focus();
          return;
        }
        return afterLogin();
      }).catch(function (err) {
        setLoginError(err.status === 429 ? "Too many attempts. Please wait 15 minutes and try again." : err.message);
      });
    });

    mfaForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var code = $("#mfa-code").value.trim();
      api("POST", "auth/mfa/verify", { challenge: pendingChallenge, code: code }).then(function () {
        return afterLogin();
      }).catch(function (err) {
        setLoginError(err.message);
      });
    });

    $("#login-password").value = "";
  }

  function afterLogin() {
    return api("GET", "auth/me").then(function (me) {
      state.user = me;
      state.perms = me.permissions || [];
      $("#login-password").value = "";
      setLoginError("");
      showAdmin();
      if (me.must_change_password) {
        toast("Please change your password under My Account.", "error");
      }
    });
  }

  function logout() {
    api("POST", "auth/logout").catch(function () {}).then(function () {
      state.user = null;
      showLogin();
      setLoginError("");
    });
  }

  function restoreSession() {
    api("GET", "auth/me").then(function (me) {
      state.user = me;
      state.perms = me.permissions || [];
      showAdmin();
    }).catch(showLogin);
  }

  /* ---------- Enquiries & dashboard ---------- */
  function loadEnquiries() {
    if (!can("enquiries:read")) return;
    api("GET", "admin/enquiries?per_page=100").then(function (res) {
      state.enquiries = res.items || [];
      renderDashboard();
      renderEnquiries();
    }).catch(function (e) { toast(e.message, "error"); });
  }

  function renderDashboard() {
    var list = state.enquiries;
    $("#stat-total").textContent = list.length;
    $("#stat-new").textContent = list.filter(function (e) { return e.status === "New"; }).length;
    $("#stat-reviewed").textContent = list.filter(function (e) { return e.status === "Reviewed"; }).length;
    $("#stat-quotes").textContent = list.filter(function (e) { return e.type === "Quotation request"; }).length;
    $("#nav-enquiry-count").textContent = list.filter(function (e) { return e.status === "New"; }).length || "";
    var recent = list.slice(0, 6);
    $("#recent-table").innerHTML = recent.map(function (e) {
      return "<tr><td>" + esc(e.id) + "</td><td>" + esc(e.type) + "</td><td>" + esc(e.name) + "</td><td>" +
        fmtDate(e.created_at) + "</td><td>" + esc(e.status) + '</td><td><button class="btn btn-outline btn-sm" data-open="' +
        esc(e.id) + '">View</button></td></tr>';
    }).join("");
    $("#recent-empty").style.display = recent.length ? "none" : "";
  }

  function renderEnquiries() {
    $("#enquiries-table").innerHTML = state.enquiries.map(function (e) {
      return "<tr><td>" + esc(e.id) + "</td><td>" + esc(e.type) + "</td><td>" + esc(e.name) + "</td><td>" +
        esc(e.phone) + (e.email ? "<br>" + esc(e.email) : "") + "</td><td>" + fmtDate(e.created_at) +
        "</td><td>" + esc(e.status) + '</td><td><button class="btn btn-outline btn-sm" data-open="' +
        esc(e.id) + '">Open</button></td></tr>';
    }).join("");
    $("#enquiries-empty").style.display = state.enquiries.length ? "none" : "";
  }

  function openEnquiry(id) {
    api("GET", "admin/enquiries/" + encodeURIComponent(id)).then(function (e) {
      currentEnquiryId = e.id;
      var rows = [
        ["Reference", e.id], ["Type", e.type], ["Status", e.status], ["Name", e.name],
        ["Phone", e.phone], ["Email", e.email || "—"], ["Project type", e.project_type || "—"],
        ["Location", e.location || "—"], ["Received", fmtDate(e.created_at)], ["Description", e.description || "—"],
        ["Notes", e.notes || "—"]
      ];
      $("#modal-body").innerHTML = rows.map(function (r) {
        return "<dt>" + esc(r[0]) + "</dt><dd>" + esc(r[1]) + "</dd>";
      }).join("") + (e.attachments && e.attachments.length
        ? "<dt>Attachments</dt><dd>" + e.attachments.map(function (a) {
            return '<a href="#" data-attachment="' + esc(e.id) + '|' + esc(a.id) + '">' + esc(a.name) + "</a>";
          }).join("<br>") + "</dd>"
        : "");
      $("#modal-title").textContent = "Enquiry " + e.id;
      $("#modal-mark-reviewed").style.display = can("enquiries:write") ? "" : "none";
      $("#modal-delete").style.display = can("enquiries:delete") ? "" : "none";
      $("#enquiry-modal").classList.add("open");
      $("#modal-close").focus();
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function downloadAttachment(eid, aid) {
    fetch(API + "admin/enquiries/" + encodeURIComponent(eid) + "/attachments/" + encodeURIComponent(aid),
      { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("Could not download the attachment."); return r.blob(); })
      .then(function (blob) {
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url; a.download = "attachment-" + aid; document.body.appendChild(a); a.click();
        setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1000);
      })
      .catch(function (err) { toast(err.message, "error"); });
  }

  function closeModal() { $("#enquiry-modal").classList.remove("open"); currentEnquiryId = null; }

  /* ---------- Projects ---------- */
  function resetProjectForm() {
    $("#project-form").reset();
    $("#project-id").value = "";
    $("#project-form-title").textContent = "Add a Project";
    $("#project-cancel").style.display = "none";
  }
  function loadProjects() {
    api("GET", "admin/projects").then(function (res) {
      state.projects = res.items || [];
      renderProjects();
    }).catch(function (e) { toast(e.message, "error"); });
  }
  function renderProjects() {
    $("#projects-table").innerHTML = state.projects.map(function (p) {
      return "<tr><td>" + esc(p.title) + "</td><td>" + esc(p.category) + "</td><td>" + esc(p.location) +
        "</td><td>" + esc(p.status) + '</td><td><div class="row-actions">' +
        '<button class="btn btn-outline btn-sm" data-edit-project="' + p.id + '">Edit</button>' +
        '<button class="btn btn-danger btn-sm" data-del-project="' + p.id + '">Delete</button></div></td></tr>';
    }).join("");
    $("#projects-empty-admin").style.display = state.projects.length ? "none" : "";
  }
  function saveProject(ev) {
    ev.preventDefault();
    var id = $("#project-id").value;
    var title = $("#project-title").value.trim();
    if (!title) { toast("Please enter a project title.", "error"); return; }
    var file = $("#project-image").files[0];
    var uploadP = Promise.resolve(null);
    if (file) {
      var fd = new FormData();
      fd.append("file", file);
      uploadP = api("POST", "admin/uploads", fd);
    }
    uploadP.then(function (up) {
      var body = {
        title: title,
        category: $("#project-category").value.trim() || "Construction",
        location: $("#project-location").value.trim(),
        status: $("#project-status").value,
        description: $("#project-description").value.trim(),
        illustrative: false,
        enabled: true
      };
      if (up) body.image = up.path;
      if (id) return api("PATCH", "admin/projects/" + id, body);
      body.slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "").slice(0, 60) +
        "-" + Date.now().toString(36);
      return api("POST", "admin/projects", body);
    }).then(function () {
      toast("Project saved. Click “Rebuild site” to publish changes.");
      resetProjectForm();
      loadProjects();
    }).catch(function (err) { toast(err.message, "error"); });
  }
  function editProject(id) {
    var p = state.projects.filter(function (x) { return String(x.id) === String(id); })[0];
    if (!p) return;
    $("#project-id").value = p.id;
    $("#project-title").value = p.title;
    $("#project-category").value = p.category;
    $("#project-location").value = p.location;
    $("#project-status").value = p.status;
    $("#project-description").value = p.description;
    $("#project-form-title").textContent = "Edit Project";
    $("#project-cancel").style.display = "";
    $("#project-title").focus();
  }
  function deleteProject(id) {
    if (!confirm("Delete this project?")) return;
    api("DELETE", "admin/projects/" + id).then(function () {
      toast("Project deleted.");
      loadProjects();
    }).catch(function (e) { toast(e.message, "error"); });
  }

  /* ---------- FAQs ---------- */
  function resetFaqForm() {
    $("#faq-form").reset();
    $("#faq-id").value = "";
    $("#faq-form-title").textContent = "Add a FAQ";
  }
  function loadFaqs() {
    api("GET", "admin/faqs").then(function (res) {
      state.faqs = res.items || [];
      $("#faqs-list").innerHTML = state.faqs.length ? state.faqs.map(function (f) {
        return '<div class="editor-card"><strong>' + esc(f.question) + "</strong><p>" + esc(f.answer) +
          '</p><div class="row-actions">' +
          '<button class="btn btn-outline btn-sm" data-edit-faq="' + f.id + '">Edit</button>' +
          '<button class="btn btn-danger btn-sm" data-del-faq="' + f.id + '">Delete</button></div></div>';
      }).join("") : '<div class="empty-state"><strong>No FAQs</strong></div>';
    }).catch(function (e) { toast(e.message, "error"); });
  }
  function saveFaq(ev) {
    ev.preventDefault();
    var id = $("#faq-id").value;
    var body = { question: $("#faq-q").value.trim(), answer: $("#faq-a").value.trim(), enabled: true };
    if (!body.question || !body.answer) { toast("Question and answer are required.", "error"); return; }
    var p = id ? api("PATCH", "admin/faqs/" + id, body) : api("POST", "admin/faqs", body);
    p.then(function () { toast("FAQ saved. Click “Rebuild site” to publish."); resetFaqForm(); loadFaqs(); })
      .catch(function (e) { toast(e.message, "error"); });
  }
  function editFaq(id) {
    var f = state.faqs.filter(function (x) { return String(x.id) === String(id); })[0];
    if (!f) return;
    $("#faq-id").value = f.id;
    $("#faq-q").value = f.question;
    $("#faq-a").value = f.answer;
    $("#faq-form-title").textContent = "Edit FAQ";
    $("#faq-q").focus();
  }
  function deleteFaq(id) {
    if (!confirm("Delete this FAQ?")) return;
    api("DELETE", "admin/faqs/" + id).then(function () { toast("FAQ deleted."); loadFaqs(); })
      .catch(function (e) { toast(e.message, "error"); });
  }

  /* ---------- Services ---------- */
  function loadServices() {
    api("GET", "admin/services").then(function (res) {
      state.services = res.items || [];
      var canEdit = can("content:write");
      $("#services-list").innerHTML = state.services.map(function (s) {
        return '<div class="editor-card" data-service="' + s.id + '"><h3>' + esc(s.name) + "</h3>" +
          '<div class="field"><label for="svc-short-' + s.id + '">Summary</label>' +
          '<input type="text" id="svc-short-' + s.id + '" value="' + esc(s.short) + '"' + (canEdit ? "" : " disabled") + "></div>" +
          '<div class="field"><label for="svc-desc-' + s.id + '">Description</label>' +
          '<textarea rows="4" id="svc-desc-' + s.id + '"' + (canEdit ? "" : " disabled") + ">" + esc(s.description) + "</textarea></div>" +
          (canEdit ? '<div class="row-actions"><button class="btn btn-primary btn-sm" data-save-service="' + s.id + '">Save</button></div>' : "") +
          "</div>";
      }).join("");
    }).catch(function (e) { toast(e.message, "error"); });
  }
  function saveService(id) {
    var body = {
      short: $("#svc-short-" + id).value.trim(),
      description: $("#svc-desc-" + id).value.trim()
    };
    if (!body.short || !body.description) { toast("Summary and description are required.", "error"); return; }
    api("PATCH", "admin/services/" + id, body).then(function () {
      toast("Service saved. Click “Rebuild site” to publish.");
    }).catch(function (e) { toast(e.message, "error"); });
  }

  /* ---------- Settings ---------- */
  function loadSettings() {
    if (!can("settings:read")) return;
    api("GET", "admin/settings").then(function (s) {
      state.settings = s;
      $("#set-phone").value = s.phone_display || "";
      $("#set-whatsapp").value = s.whatsapp_number || "";
      $("#set-whatsapp-confirmed").checked = s.whatsapp_confirmed === "true";
      $("#set-hours").value = s.hours || "";
      $("#set-hours-note").value = s.hours_note || "";
      var editable = can("settings:write");
      $$("#settings-form input, #settings-form textarea, #settings-form button[type=submit]").forEach(function (el) {
        el.disabled = !editable;
      });
    }).catch(function (e) { toast(e.message, "error"); });
  }
  function saveSettings(ev) {
    ev.preventDefault();
    var body = {
      phone_display: $("#set-phone").value.trim(),
      whatsapp_number: $("#set-whatsapp").value.replace(/\D/g, ""),
      whatsapp_confirmed: $("#set-whatsapp-confirmed").checked,
      hours: $("#set-hours").value.trim(),
      hours_note: $("#set-hours-note").value.trim()
    };
    api("PATCH", "admin/settings", body).then(function () {
      toast("Settings saved. Click “Rebuild site” to publish.");
      loadSettings();
    }).catch(function (e) { toast(e.message, "error"); });
  }

  /* ---------- Audit ---------- */
  function loadAudit() {
    if (!can("audit:read")) return;
    api("GET", "admin/audit?per_page=100").then(function (res) {
      var items = res.items || [];
      $("#audit-table").innerHTML = items.map(function (a) {
        return "<tr><td>" + fmtDate(a.ts) + "</td><td>" + esc(a.action) + "</td><td>" + esc(a.actor) + " · " +
          esc(a.detail || "") + "</td></tr>";
      }).join("");
      $("#audit-empty").style.display = items.length ? "none" : "";
    }).catch(function (e) { toast(e.message, "error"); });
  }


  /* ---------- Account: password & MFA ---------- */
  function loadAccount() {
    var on = !!(state.user && state.user.mfa_enabled);
    $("#mfa-status").textContent = on ? "Two-factor authentication is enabled on your account."
                                      : "Two-factor authentication is not enabled.";
    $("#mfa-setup-btn").style.display = on ? "none" : "";
    $("#mfa-disable-btn").style.display = on ? "" : "none";
    $("#mfa-setup").style.display = "none";
  }
  function changePassword(ev) {
    ev.preventDefault();
    var body = { current_password: $("#pw-current").value, new_password: $("#pw-new").value };
    api("POST", "auth/change-password", body).then(function () {
      toast("Password changed. Please sign in again.");
      $("#password-form").reset();
      logout();
    }).catch(function (e) { toast(e.message, "error"); });
  }
  function startMfaSetup() {
    api("POST", "auth/mfa/setup").then(function (r) {
      $("#mfa-secret").textContent = r.secret;
      $("#mfa-setup").style.display = "";
    }).catch(function (e) { toast(e.message, "error"); });
  }
  function confirmMfa(ev) {
    ev.preventDefault();
    api("POST", "auth/mfa/confirm", { code: $("#mfa-confirm-code").value.trim() }).then(function () {
      toast("Two-factor authentication enabled.");
      return api("GET", "auth/me");
    }).then(function (me) { state.user = me; loadAccount(); })
      .catch(function (e) { toast(e.message, "error"); });
  }
  function disableMfa() {
    var code = prompt("Enter a current authenticator code to disable two-factor authentication:");
    if (!code) return;
    api("POST", "auth/mfa/disable", { code: code.trim() }).then(function () {
      toast("Two-factor authentication disabled.");
      return api("GET", "auth/me");
    }).then(function (me) { state.user = me; loadAccount(); })
      .catch(function (e) { toast(e.message, "error"); });
  }

  /* ---------- Rebuild & backup (owner/admin) ---------- */
  function addToolbar() {
    var bar = document.createElement("div");
    bar.className = "row-actions";
    bar.style.cssText = "margin:0 0 1rem;";
    bar.innerHTML =
      (can("content:write") ? '<button class="btn btn-primary btn-sm" type="button" id="rebuild-btn">Rebuild site</button>' : "") +
      (can("backup:write") ? '<button class="btn btn-outline btn-sm" type="button" id="backup-btn">Download backup</button>' : "");
    $("#admin-view main").insertBefore(bar, $("#admin-view main").firstChild);
    var rb = $("#rebuild-btn");
    if (rb) rb.addEventListener("click", function () {
      rb.disabled = true;
      api("POST", "admin/rebuild").then(function () { toast("Site rebuilt. Changes are now live."); })
        .catch(function (e) { toast(e.message, "error"); })
        .then(function () { rb.disabled = false; });
    });
    var bb = $("#backup-btn");
    if (bb) bb.addEventListener("click", function () {
      fetch(API + "admin/backup", { credentials: "same-origin", headers: { "X-CSRF-Token": csrfToken() } })
        .then(function (r) { if (!r.ok) throw new Error("Backup failed."); return r.blob(); })
        .then(function (blob) {
          var url = URL.createObjectURL(blob);
          var a = document.createElement("a");
          a.href = url; a.download = "mlc-backup.zip"; document.body.appendChild(a); a.click();
          setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1000);
        }).catch(function (e) { toast(e.message, "error"); });
    });
  }

  /* ---------- Wiring ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    initLogin();

    $$("[data-admin-tab]").forEach(function (b) {
      b.addEventListener("click", function () { showTab(b.dataset.adminTab); });
    });

    document.addEventListener("click", function (ev) {
      var t = ev.target;
      if (t.dataset.open) return openEnquiry(t.dataset.open);
      if (t.dataset.attachment) {
        ev.preventDefault();
        var parts = t.dataset.attachment.split("|");
        return downloadAttachment(parts[0], parts[1]);
      }
      if (t.dataset.editProject) return editProject(t.dataset.editProject);
      if (t.dataset.delProject) return deleteProject(t.dataset.delProject);
      if (t.dataset.editFaq) return editFaq(t.dataset.editFaq);
      if (t.dataset.delFaq) return deleteFaq(t.dataset.delFaq);
      if (t.dataset.saveService) return saveService(t.dataset.saveService);
    });

    var pf = $("#project-form"); if (pf) pf.addEventListener("submit", saveProject);
    var pc = $("#project-cancel"); if (pc) pc.addEventListener("click", resetProjectForm);
    var ff = $("#faq-form"); if (ff) ff.addEventListener("submit", saveFaq);
    var fc = $("#faq-cancel"); if (fc) fc.addEventListener("click", resetFaqForm);
    var sf = $("#settings-form"); if (sf) sf.addEventListener("submit", saveSettings);
    var sr = $("#settings-reset"); if (sr) sr.addEventListener("click", loadSettings);

    var mr = $("#modal-mark-reviewed");
    if (mr) mr.addEventListener("click", function () {
      if (!currentEnquiryId) return;
      api("PATCH", "admin/enquiries/" + currentEnquiryId, { status: "Reviewed" }).then(function () {
        toast("Marked as reviewed.");
        closeModal(); loadEnquiries();
      }).catch(function (e) { toast(e.message, "error"); });
    });
    var md = $("#modal-delete");
    if (md) md.addEventListener("click", function () {
      if (!currentEnquiryId || !confirm("Permanently delete this enquiry and its attachments?")) return;
      api("DELETE", "admin/enquiries/" + currentEnquiryId).then(function () {
        toast("Enquiry deleted."); closeModal(); loadEnquiries();
      }).catch(function (e) { toast(e.message, "error"); });
    });
    var pwf = $("#password-form"); if (pwf) pwf.addEventListener("submit", changePassword);
    var mfs = $("#mfa-setup-btn"); if (mfs) mfs.addEventListener("click", startMfaSetup);
    var mfc = $("#mfa-confirm-form"); if (mfc) mfc.addEventListener("submit", confirmMfa);
    var mfd = $("#mfa-disable-btn"); if (mfd) mfd.addEventListener("click", disableMfa);
    var mc = $("#modal-close");
    if (mc) mc.addEventListener("click", closeModal);

    addToolbar();
    restoreSession();
  });
})();
