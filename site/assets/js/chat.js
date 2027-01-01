/* ============================================================
   Matloane and Lucas Construction (Pty) Ltd — chat.js
   Rule-based customer-support assistant.
   Answers ONLY from approved, verified company information.
   Never invents services, prices, qualifications, projects,
   availability or guarantees. Unknown topics -> contact us.
   ============================================================ */
(function () {
  "use strict";

  var C = (window.MLC && window.MLC.COMPANY) || {
    phoneDisplay: "073 196 9968",
    whatsapp: "27731969968",
    address: "1 Keats Place, Dassen Road, Bloubosrand, Randburg, 2188, South Africa",
    hours: "Open 24 hours, Monday to Sunday",
    hoursNote: "Our business listing shows 24-hour availability, Monday to Sunday. Hours may differ — please confirm when you contact us.",
    mapsDirections: "https://www.google.com/maps/dir/?api=1&destination=1%20Keats%20Place%2C%20Dassen%20Road%2C%20Bloubosrand%2C%20Randburg%2C%202188%2C%20South%20Africa"
  };

  var SERVICES = [
    "General building construction",
    "Residential construction",
    "Commercial construction",
    "Renovations, extensions & additions",
    "Roofing",
    "Painting, plastering & tiling",
    "Brickwork & concrete work",
    "Building maintenance & repairs",
    "Project management & site supervision"
  ];

  /* WhatsApp is only mentioned when the owner has confirmed availability.
     Settings come from the server API (window.MLC.getSettings), read at answer time. */
  function waSettings() {
    return (window.MLC && window.MLC.getSettings && window.MLC.getSettings()) || {};
  }
  function waEnabled() { return waSettings().whatsapp_confirmed === true; }
  function waNumber() { return String(waSettings().whatsapp_number || "").replace(/\D/g, ""); }
  function waLink(text) {
    return "https://wa.me/" + waNumber() + "?text=" + encodeURIComponent(text || "Hello Matloane and Lucas Construction, I have a question.");
  }
  function waSuffix() {
    return waEnabled() && waNumber()
      ? " or message us on <a href='" + waLink() + "' target='_blank' rel='noopener'>WhatsApp</a>"
      : "";
  }
  function waEnding() {
    return waEnabled() && waNumber()
      ? " or message us on <a href='" + waLink() + "' target='_blank' rel='noopener'>WhatsApp</a>"
      : " or use the <a href='contact.html'>contact form</a>";
  }

  /* Knowledge base: keyword patterns -> approved answers */
  var RULES = [
    {
      keys: ["service", "services", "what do you do", "offer", "work do you"],
      reply: "Construction categories we can discuss include: " + SERVICES.join(", ") + ". " +
        "Visit our <a href='services.html'>Services page</a> for details, or tell me about your project and I can point you to the right place."
    },
    {
      keys: ["quote", "quotation", "price", "cost", "how much", "estimate", "budget"],
      reply: "I can't provide prices or quotations — those depend on the scope of your project. " +
        "The best next step is to submit a <a href='quote.html'>quotation request</a> with your project details, or call us on <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>. " +
        "A quotation is only confirmed after your requirements have been discussed — submitting the form does not mean a price is final."
    },
    {
      keys: ["phone", "call", "number", "contact", "talk", "speak"],
      reply: "You can reach us on <a href='tel:+27731969968'>" + C.phoneDisplay + "</a> (tap to call){{WA_SUFFIX}}. " +
        "You can also use the <a href='contact.html'>contact form</a>."
    },
    {
      keys: ["whatsapp", "whats app", "wa"],
      reply: function () {
        return waEnabled() && waNumber()
          ? "You can message us on WhatsApp by tapping <a href='" + waLink() + "' target='_blank' rel='noopener'>this link</a>, or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
          : "WhatsApp is not currently offered for this number. Please call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a> or use the <a href='contact.html'>contact form</a>.";
      }
    },
    {
      keys: ["hour", "open", "when", "time", "24"],
      reply: C.hoursNote + " (" + C.hours + ")"
    },
    {
      keys: ["where", "address", "location", "direction", "find you", "map", "randburg", "bloubosrand"],
      reply: "We are based at <strong>" + C.address + "</strong>. " +
        "You can open <a href='" + C.mapsDirections + "' target='_blank' rel='noopener'>step-by-step directions in Google Maps</a>, or see our <a href='location.html'>Location page</a>."
    },
    {
      keys: ["process", "how does it work", "steps", "start", "begin"],
      reply: "Our typical process is: <strong>1)</strong> Consultation & site visit, <strong>2)</strong> Planning & quotation, <strong>3)</strong> Preparation & scheduling, " +
        "<strong>4)</strong> Construction with progress updates, <strong>5)</strong> Quality checks & handover. See the full <a href='process.html'>Our Process page</a>."
    },
    {
      keys: ["project", "portfolio", "work you have done", "previous", "gallery", "photos"],
      reply: "Our project portfolio is being built up with real project photographs. The images currently shown on the <a href='projects.html'>Projects page</a> are clearly labelled illustrative examples — not completed company projects. " +
        "If you'd like to discuss the type of work you have in mind, <a href='quote.html'>request a quotation</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["renovation", "extend", "extension", "addition", "alteration"],
      reply: "Renovations, extensions and additions are among the construction categories we can discuss. " +
        "Tell us more via the <a href='quote.html'>quotation request form</a> — include your location and a description of the work, and photos if you have them."
    },
    {
      keys: ["roof", "roofing", "leak"],
      reply: "Roofing work is one of the categories we can discuss. For an accurate response, please share details through the <a href='quote.html'>quotation request form</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["paint", "plaster", "tile", "tiling"],
      reply: "Painting, plastering and tiling are among the categories we can discuss. Please send your requirements through the <a href='quote.html'>quotation request form</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["brick", "concrete", "wall"],
      reply: "Brickwork and concrete work are among the categories we can discuss. Please send your requirements through the <a href='quote.html'>quotation request form</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["maintenance", "repair", "fix"],
      reply: "Building maintenance and repairs are among the categories we can discuss. Please send your requirements through the <a href='quote.html'>quotation request form</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["residential", "house", "home", "new build"],
      reply: "For residential construction, we can discuss your requirements after a consultation. Start with a <a href='quote.html'>quotation request</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["commercial", "office", "business", "shop"],
      reply: "For commercial construction, we can discuss your requirements after a consultation. Start with a <a href='quote.html'>quotation request</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>."
    },
    {
      keys: ["about", "who are you", "company", "matloane"],
      reply: "<strong>Matloane and Lucas Construction (Pty) Ltd</strong> is a construction company based in Bloubosrand, Randburg, Johannesburg. " +
        "Our focus is professional service, attention to detail and quality workmanship. Learn more on the <a href='about.html'>About page</a>."
    },
    {
      keys: ["hello", "hi", "hey", "good morning", "good afternoon", "good day"],
      reply: "Hello! How can I help you today? I can explain our services, the quotation process, our location and contact details. You can also tap a quick option below."
    },
    {
      keys: ["thank", "thanks", "great", "perfect"],
      reply: "You're welcome! If you'd like to take the next step, you can <a href='quote.html'>request a quotation</a>, call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>{{WA_ENDING}}."
    },
    {
      keys: ["guarantee", "warranty", "certified", "accredited", "insured", "licensed", "qualification"],
      reply: "I don't have verified information about guarantees, warranties, certifications or qualifications to share. " +
        "Please ask us directly on <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>{{WA_ENDING}} so we can answer accurately."
    },
    {
      keys: ["how long", "duration", "timeline", "deadline"],
      reply: "Project timelines depend on the scope of work, so I can't give a duration without knowing your project. " +
        "Share your requirements through the <a href='quote.html'>quotation request form</a> or call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a> to discuss."
    }
  ];

  var FALLBACK = "I don't have that information available. I can help with our services, the quotation process, contact details, location and operating hours. " +
    "For anything else, please call <a href='tel:+27731969968'>" + C.phoneDisplay + "</a>{{WA_ENDING}} — we'll be happy to help.";

  function resolve(reply) {
    var r = typeof reply === "function" ? reply() : reply;
    return r.replace("{{WA_ENDING}}", waEnding()).replace("{{WA_SUFFIX}}", waSuffix());
  }

  function answer(text) {
    var t = " " + text.toLowerCase() + " ";
    for (var i = 0; i < RULES.length; i++) {
      for (var j = 0; j < RULES[i].keys.length; j++) {
        if (t.indexOf(RULES[i].keys[j]) > -1) return resolve(RULES[i].reply);
      }
    }
    return resolve(FALLBACK);
  }

  /* ---------- Widget wiring ---------- */
  function init() {
    var toggle = $("#chat-toggle");
    var panel = $("#chat-panel");
    var closeBtn = $("#chat-close");
    var body = $("#chat-body");
    var input = $("#chat-input-field");
    var sendBtn = $("#chat-send");
    var quick = $("#chat-quick");
    if (!toggle || !panel || !body) return;

    var greeted = false;
    function open() {
      panel.classList.add("open");
      toggle.setAttribute("aria-expanded", "true");
      if (!greeted) {
        greeted = true;
        addMsg("bot", "Hello, and welcome to <strong>Matloane and Lucas Construction (Pty) Ltd</strong>. I'm the website assistant. " +
          "I can help with our services, how to request a quotation, contact details, location and hours. How can I help you today?");
      }
      if (input) input.focus();
    }
    function close() {
      panel.classList.remove("open");
      toggle.setAttribute("aria-expanded", "false");
    }
    function addMsg(who, html) {
      var div = document.createElement("div");
      div.className = "msg " + who;
      div.innerHTML = html;
      body.appendChild(div);
      body.scrollTop = body.scrollHeight;
    }
    function send(text) {
      var value = (text || "").trim();
      if (!value) return;
      addMsg("user", value.replace(/</g, "&lt;"));
      setTimeout(function () { addMsg("bot", answer(value)); }, 450);
    }

    toggle.addEventListener("click", function () {
      panel.classList.contains("open") ? close() : open();
    });
    if (closeBtn) closeBtn.addEventListener("click", close);
    if (sendBtn) sendBtn.addEventListener("click", function () { send(input.value); input.value = ""; });
    if (input) input.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { send(input.value); input.value = ""; }
    });
    if (quick) {
      $$("button", quick).forEach(function (b) {
        b.addEventListener("click", function () { send(b.textContent); });
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
