#!/usr/bin/env python3
"""
Matloane and Lucas Construction (Pty) Ltd — static site builder.

Reads page templates from site/pages/, injects the shared header/footer
from site/partials/, generates individual service pages from SERVICES data,
copies assets, and writes robots.txt + sitemap.xml into dist/.

Usage:  python3 build.py
Output: dist/  (deploy this folder to any static host)
"""
import os
import shutil
import html

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(ROOT, "site")
PAGES = os.path.join(SITE, "pages")
PARTIALS = os.path.join(SITE, "partials")
ASSETS = os.path.join(SITE, "assets")
DIST = os.environ.get("MLC_DIST_DIR") or os.path.join(ROOT, "dist")

BASE_URL = "https://www.matloaneandlucas.co.za"
LASTMOD = "2026-12-30"

# ---------------------------------------------------------------------------
# Services data (single source of truth for service pages + grids)
# ---------------------------------------------------------------------------
SERVICES = [
    {
        "slug": "service-general-building-construction",
        "name": "General Building Construction",
        "short": "Complete building construction, from foundations to final finishes.",
        "image": "general.jpg",
        "alt": "Building construction site with a rising concrete structure and scaffolding",
        "description": "General building construction covers the full scope of building work — from setting out and foundations through to structure, walls, roof and finishes. Whether you are building something new or adding to what already exists, we approach the work with proper planning, careful execution and attention to detail at every stage.",
        "benefits": [
            "Single point of contact for your building project",
            "Structured planning before work begins",
            "Attention to detail from foundation to finish",
            "Clear communication throughout the build",
            "Quality workmanship you can stand behind",
        ],
        "applications": [
            ("New Buildings", "Complete building construction for new structures, planned and executed properly."),
            ("Extensions & Additions", "Building onto existing structures with care and proper integration."),
            ("Structural Work", "Foundations, slabs, walls and structural elements built to last."),
            ("Building Alterations", "Changes and improvements to existing buildings, done carefully."),
            ("Commercial Building Work", "Building work for business properties, executed professionally."),
        ],
        "meta": "General building construction in Randburg, Johannesburg — foundations to final finishes. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "general building construction Randburg, builders Johannesburg, building contractor Randburg, construction company Johannesburg",
    },
    {
        "slug": "service-residential-construction",
        "name": "Residential Construction",
        "short": "New homes and residential building work, built with care.",
        "image": "residential.jpg",
        "alt": "Modern residential house under construction with brick walls and scaffolding",
        "description": "Residential construction is about building homes that are solid, comfortable and built to last. From foundations and structure to walls, roof and finishes, we work with you from the planning stage through to handover — keeping you informed and involved as your home takes shape.",
        "benefits": [
            "Built around your requirements and budget discussion",
            "Clear communication from start to finish",
            "Attention to detail in structure and finishes",
            "Professional, structured approach",
            "Quality workmanship on every home",
        ],
        "applications": [
            ("New Homes", "Complete residential builds from foundation to finish."),
            ("Home Extensions", "Additional space built to match your existing home."),
            ("Additions & Alterations", "Changes and upgrades to improve your living space."),
            ("Boundary Walls", "Solid boundary and perimeter wall construction."),
            ("Residential Repairs", "Repairs and upgrades to keep your home in good condition."),
        ],
        "meta": "Residential construction in Randburg, Johannesburg — new homes, extensions and alterations. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "residential construction Randburg, house builders Johannesburg, new home construction Randburg, home extensions Johannesburg",
    },
    {
        "slug": "service-commercial-construction",
        "name": "Commercial Construction",
        "short": "Commercial buildings and improvements for businesses.",
        "image": "commercial.jpg",
        "alt": "Commercial office building under construction with a tower crane",
        "description": "Commercial construction requires a different kind of thinking — practical, efficient and built for business use. We can discuss commercial building projects, improvements and alterations, with the same professional standards and attention to detail we bring to every job.",
        "benefits": [
            "Practical approach suited to business needs",
            "Professional planning and execution",
            "Attention to detail and quality finishes",
            "Clear communication throughout",
            "Reliable, structured process",
        ],
        "applications": [
            ("Commercial Buildings", "New commercial structures built for business use."),
            ("Office Improvements", "Upgrades and improvements to office spaces."),
            ("Retail Alterations", "Changes and improvements to shops and retail premises."),
            ("Industrial Building Work", "Building work for industrial properties."),
            ("Commercial Extensions", "Additional space for growing businesses."),
        ],
        "meta": "Commercial construction in Randburg, Johannesburg — buildings, improvements and alterations for businesses. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "commercial construction Randburg, commercial builders Johannesburg, office construction Randburg, business building contractor",
    },
    {
        "slug": "service-renovations-extensions",
        "name": "Renovations, Extensions & Additions",
        "short": "Transform existing spaces with renovations and extensions.",
        "image": "renovation.jpg",
        "alt": "Home renovation in progress with newly plastered walls",
        "description": "Renovations, extensions and additions let you improve the space you already have. Whether you are updating a kitchen, adding a room, extending a living area or refreshing an entire property, we help you plan the work properly and execute it with care.",
        "benefits": [
            "Make the most of your existing property",
            "Planned properly before work begins",
            "Careful workmanship in existing spaces",
            "Clear communication throughout",
            "Quality finishes that match your home",
        ],
        "applications": [
            ("Home Renovations", "Full or partial renovations to refresh your property."),
            ("Room Extensions", "Additional rooms and living space."),
            ("Kitchen & Bathroom Upgrades", "Modernised, functional kitchens and bathrooms."),
            ("Additions & Alterations", "Changes that improve how your property works."),
            ("Property Improvements", "General improvements that add value and comfort."),
        ],
        "meta": "Renovations, extensions and additions in Randburg, Johannesburg. Transform your existing property — request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "renovations Randburg, home extensions Johannesburg, building additions Randburg, property improvements Johannesburg",
    },
    {
        "slug": "service-roofing",
        "name": "Roofing",
        "short": "Roofing work for residential and commercial properties.",
        "image": "roofing.jpg",
        "alt": "Roofer installing roof tiles on a pitched residential roof",
        "description": "A roof protects everything beneath it. We can discuss roofing work including repairs, replacements and new roof installations — carried out carefully, with attention to detail and proper finishing.",
        "benefits": [
            "Protects your property from the elements",
            "Careful, professional installation",
            "Attention to detail in finishing",
            "Suitable for homes and businesses",
            "Discussed and planned before work begins",
        ],
        "applications": [
            ("Roof Repairs", "Fixing leaks, damaged tiles and worn roofing."),
            ("New Installations", "Complete new roofs for new and existing buildings."),
            ("Roof Replacements", "Replacing ageing or damaged roof coverings."),
            ("Leak Repairs", "Finding and fixing the source of roof leaks."),
            ("Roof Maintenance", "Keeping roofs in good condition over time."),
        ],
        "meta": "Roofing services in Randburg, Johannesburg — repairs, replacements and new installations. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "roofing Randburg, roof repairs Johannesburg, roof installation Randburg, roofers Johannesburg",
    },
    {
        "slug": "service-painting-plastering-tiling",
        "name": "Painting, Plastering & Tiling",
        "short": "Interior and exterior finishes that complete the look.",
        "image": "painting.jpg",
        "alt": "Professional painter applying paint to an interior wall",
        "description": "Finishes are what turn a structure into a space. Our painting, plastering and tiling work brings the clean, polished look that completes a build or renovation — inside and out.",
        "benefits": [
            "Clean, professional finishes",
            "Transforms the look of any space",
            "Careful preparation before finishing",
            "Suitable for new builds and renovations",
            "Attention to detail throughout",
        ],
        "applications": [
            ("Interior Painting", "Fresh, clean paintwork for living and working spaces."),
            ("Exterior Painting", "Durable exterior finishes that protect and beautify."),
            ("Plastering & Skimming", "Smooth, even wall finishes inside and out."),
            ("Tiling", "Kitchens, bathrooms and feature tiling."),
            ("Feature Walls", "Statement finishes that complete a space."),
        ],
        "meta": "Painting, plastering and tiling in Randburg, Johannesburg — interior and exterior finishes. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "painting Randburg, plastering Johannesburg, tiling Randburg, house painters Johannesburg",
    },
    {
        "slug": "service-brickwork-concrete",
        "name": "Brickwork & Concrete Work",
        "short": "Solid brickwork and concrete work for lasting structures.",
        "image": "brickwork.jpg",
        "alt": "Bricklayer laying red bricks with mortar on a construction wall",
        "description": "Brickwork and concrete form the backbone of most buildings. We can discuss brick and block work, concrete foundations, slabs and structures — executed with the care and precision that lasting buildings require.",
        "benefits": [
            "Solid, lasting construction",
            "Careful, precise workmanship",
            "Foundation for quality buildings",
            "Suitable for homes and businesses",
            "Planned and executed professionally",
        ],
        "applications": [
            ("Brick & Block Walls", "Walls built with care and precision."),
            ("Concrete Foundations", "Solid foundations that buildings stand on."),
            ("Slabs & Floors", "Concrete slabs and floor structures."),
            ("Boundary Walls", "Strong, lasting boundary walls."),
            ("Structural Concrete", "Concrete elements for lasting structures."),
        ],
        "meta": "Brickwork and concrete work in Randburg, Johannesburg — walls, foundations, slabs and structures. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "brickwork Randburg, concrete work Johannesburg, bricklayers Randburg, boundary walls Johannesburg",
    },
    {
        "slug": "service-maintenance",
        "name": "Building Maintenance & Repairs",
        "short": "Ongoing maintenance and repairs to keep buildings in good condition.",
        "image": "maintenance.jpg",
        "alt": "Building maintenance worker repairing an exterior wall",
        "description": "Buildings need care over time. Our building maintenance and repair work helps keep properties in good condition — addressing small issues before they become big ones, and keeping homes and businesses looking and functioning their best.",
        "benefits": [
            "Prevents small issues becoming big problems",
            "Keeps properties in good condition",
            "Responsive, practical service",
            "Suitable for homes and businesses",
            "Honest advice on what needs attention",
        ],
        "applications": [
            ("General Repairs", "Practical repairs to keep buildings in good shape."),
            ("Wall & Plaster Repairs", "Fixing damaged walls and plasterwork."),
            ("Property Maintenance", "Ongoing upkeep for homes and businesses."),
            ("Rental Property Upkeep", "Maintenance for landlords and rental properties."),
            ("Commercial Maintenance", "Keeping business properties in good condition."),
        ],
        "meta": "Building maintenance and repairs in Randburg, Johannesburg — keep your property in good condition. Request a quotation from Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "building maintenance Randburg, building repairs Johannesburg, property maintenance Randburg, handyman Johannesburg",
    },
    {
        "slug": "service-project-management",
        "name": "Project Management & Site Supervision",
        "short": "Oversight and coordination for smooth, well-run projects.",
        "image": "management.jpg",
        "alt": "Construction project manager reviewing site progress with a tablet",
        "description": "Good projects need good oversight. Our project management and site supervision services help keep building work organised, on track and built to standard — coordinating the work and keeping you informed throughout.",
        "benefits": [
            "Organised, well-coordinated projects",
            "Work built to standard",
            "Clear progress communication",
            "Single point of contact",
            "Professional oversight from start to finish",
        ],
        "applications": [
            ("New Build Oversight", "Coordination and supervision of new builds."),
            ("Renovation Coordination", "Keeping renovation projects organised."),
            ("Multi-Stage Projects", "Oversight across complex, phased work."),
            ("Site Supervision", "On-site supervision to ensure quality."),
            ("Planning & Scheduling", "Structured planning before work begins."),
        ],
        "meta": "Project management and site supervision in Randburg, Johannesburg — organised, well-run construction projects. Contact Matloane and Lucas Construction (Pty) Ltd.",
        "keywords": "project management Randburg, site supervision Johannesburg, construction project manager Randburg, building project coordination",
    },
]

# ---------------------------------------------------------------------------
# FAQs (single source of truth; admin can override at runtime)
# ---------------------------------------------------------------------------
FAQS = [
    ("How do I request a quotation?",
     "You can submit a quotation request using our online form, call us on 073 196 9968, or use our online contact form. Please include your name, contact number, project type, project location and a description of the work required."),
    ("What information should I include in my enquiry?",
     "The more detail you can provide, the better: your name, contact number, the type of project, where the work is located, a description of what you need done, and photographs if you have them."),
    ("Do you serve Randburg and surrounding areas?",
     "We are based in Bloubosrand, Randburg, Johannesburg. Contact us to discuss projects in Randburg and the greater Johannesburg area."),
    ("How long does a project take?",
     "Project timelines depend on the scope of work. Once we understand your requirements, we can discuss realistic timeframes with you."),
    ("What are your operating hours?",
     "Our business listing shows open 24 hours, Monday to Sunday. Hours may differ, so please confirm when you contact us."),
    ("Can I send photographs of my project?",
     "Yes. You can attach photographs when you submit a quotation request online."),
    ("How does the quotation process work?",
     "Submit an enquiry, we discuss your requirements (and visit the site where appropriate), then we prepare a quotation. A quotation is only confirmed after your requirements have been discussed."),
    ("Do you work on residential and commercial projects?",
     "We can discuss both residential and commercial work, as well as renovations, extensions and maintenance. Contact us to talk through your requirements."),
    ("How do I find your location?",
     "We are at 1 Keats Place, Dassen Road, Bloubosrand, Randburg, 2188, South Africa. Use the directions link on our Location page for step-by-step navigation."),
    ("What should I expect after I submit a quotation request?",
     "We will review your details and respond using your preferred contact method. From there, we discuss your requirements and, where appropriate, arrange a site visit before preparing a quotation."),
]

# ---------------------------------------------------------------------------
# HTML builders
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Optional database content (admin-managed). When data/mlc.db exists and has
# content, the database is the source of truth so admin edits appear on the
# site after a rebuild. Otherwise the constants above are used.
# ---------------------------------------------------------------------------
DB_PATH = os.environ.get("MLC_DB_PATH") or os.path.join(ROOT, "data", "mlc.db")


def load_db_content():
    """Return (services, faqs, settings) from the database, or None."""
    if not os.path.isfile(DB_PATH):
        return None
    import json
    import sqlite3
    try:
        con = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True)
        con.row_factory = sqlite3.Row
        svc_rows = con.execute(
            "SELECT * FROM services WHERE enabled=1 ORDER BY sort_order, name"
        ).fetchall()
        faq_rows = con.execute(
            "SELECT question, answer FROM faqs WHERE enabled=1 ORDER BY sort_order, id"
        ).fetchall()
        set_rows = con.execute("SELECT key, value FROM settings").fetchall()
        con.close()
    except sqlite3.Error:
        return None
    if not svc_rows:
        return None
    services = []
    for r in svc_rows:
        services.append({
            "slug": r["slug"], "name": r["name"], "short": r["short"],
            "image": r["image"], "alt": r["alt"], "description": r["description"],
            "meta": r["meta"], "keywords": r["keywords"],
            "benefits": json.loads(r["benefits_json"] or "[]"),
            "applications": [tuple(a) for a in json.loads(r["applications_json"] or "[]")],
        })
    faqs = [(r["question"], r["answer"]) for r in faq_rows]
    settings = {r["key"]: r["value"] for r in set_rows}
    return services, faqs, settings



def load_db_projects():
    """Enabled, non-illustrative projects added by the owner via the admin panel."""
    if not os.path.isfile(DB_PATH):
        return []
    import sqlite3
    try:
        con = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True)
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT title, category, location, status, description, image FROM projects "
            "WHERE enabled=1 AND illustrative=0 ORDER BY sort_order, id"
        ).fetchall()
        con.close()
    except sqlite3.Error:
        return []
    return [dict(r) for r in rows]


def project_cards(projects):
    out = []
    for p in projects:
        img = p["image"] or ""
        src = "assets/images/" + img if img and not img.startswith("assets/") else img
        out.append(
            '<article class="card reveal">'
            '<div class="card-media">'
            f'<img src="{esc(src)}" alt="{esc(p["title"])}" loading="lazy" decoding="async">'
            f'<span class="badge">{esc(p["status"])}</span></div>'
            '<div class="card-body">'
            f'<h3>{esc(p["title"])}</h3>'
            f'<p><strong>Category:</strong> {esc(p["category"])}<br>'
            f'<strong>Location:</strong> {esc(p["location"] or "—")}</p>'
            f'<p>{esc(p["description"])}</p></div></article>'
        )
    return "\n".join(out)


THEME_SCRIPT = (
    "<script>(function(){try{var s=localStorage.getItem('mlc_theme');"
    "document.documentElement.setAttribute('data-theme',(s==='dark')?'dark':'light');}"
    "catch(e){document.documentElement.setAttribute('data-theme','light');}})();</script>\n"
)


def with_theme(html):
    return html.replace("</head>", THEME_SCRIPT + "</head>", 1)


def esc(s):
    return html.escape(s, quote=True)

def service_card(s):
    return (
        '<article class="card reveal">'
        '<div class="card-media">'
        f'<img src="assets/images/{s["image"]}" alt="{esc(s["alt"])}" loading="lazy" decoding="async">'
        "</div>"
        '<div class="card-body">'
        f'<h3><a href="{s["slug"]}.html">{esc(s["name"])}</a></h3>'
        f'<p>{esc(s["short"])}</p>'
        f'<a class="card-link" href="{s["slug"]}.html">Learn More <span aria-hidden="true">→</span></a>'
        "</div>"
        "</article>"
    )

def faq_item(q, a):
    return (
        '<details class="faq-item">'
        f"<summary>{esc(q)}"
        '<span class="faq-icon" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M12 5v14M5 12h14"/></svg></span>'
        "</summary>"
        f'<div class="faq-answer"><p>{esc(a)}</p></div>'
        "</details>"
    )

def related_cards(current_slug):
    others = [s for s in SERVICES if s["slug"] != current_slug]
    idx = SERVICES.index(next(s for s in SERVICES if s["slug"] == current_slug))
    picked = [others[(idx + i) % len(others)] for i in range(3)]
    return "\n".join(service_card(s) for s in picked)

def render_service_page(template, s):
    out = template
    out = out.replace("{{SLUG}}", s["slug"])
    out = out.replace("{{NAME}}", esc(s["name"]))
    out = out.replace("{{SHORT}}", esc(s["short"]))
    out = out.replace("{{IMAGE}}", s["image"])
    out = out.replace("{{ALT}}", esc(s["alt"]))
    out = out.replace("{{DESCRIPTION}}", esc(s["description"]))
    out = out.replace("{{META}}", esc(s["meta"]))
    out = out.replace("{{KEYWORDS}}", esc(s["keywords"]))
    out = out.replace("{{NAME_URL}}", esc(s["name"]).replace(" ", "%20"))
    benefits = "\n".join(
        '<li><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg> ' + esc(b) + "</li>"
        for b in s["benefits"]
    )
    out = out.replace("{{BENEFITS}}", benefits)
    apps = "\n".join(
        f'<div class="feature-card reveal"><h3>{esc(t)}</h3><p>{esc(d)}</p></div>'
        for t, d in s["applications"]
    )
    out = out.replace("{{APPLICATIONS}}", apps)
    out = out.replace("<!--RELATED-SERVICES-->", related_cards(s["slug"]))
    return out

# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def main():
    global SERVICES, FAQS, BASE_URL
    db_content = load_db_content()
    if db_content:
        SERVICES, FAQS, db_settings = db_content
        if db_settings.get("base_url"):
            BASE_URL = db_settings["base_url"].rstrip("/")
        print("Using database content (%d services, %d FAQs)" % (len(SERVICES), len(FAQS)))
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)

    with open(os.path.join(PARTIALS, "header.html"), encoding="utf-8") as f:
        header = f.read()
    with open(os.path.join(PARTIALS, "footer.html"), encoding="utf-8") as f:
        footer = f.read()
    with open(os.path.join(PAGES, "service-template.html"), encoding="utf-8") as f:
        service_template = f.read()

    services_grid = "\n".join(service_card(s) for s in SERVICES)
    db_projects_html = project_cards(load_db_projects())
    faq_items = "\n".join(faq_item(q, a) for q, a in FAQS)
    faq_preview = "\n".join(faq_item(q, a) for q, a in FAQS[:4])

    # Regular pages
    page_files = [f for f in os.listdir(PAGES) if f.endswith(".html") and f != "service-template.html"]
    for fname in page_files:
        with open(os.path.join(PAGES, fname), encoding="utf-8") as f:
            content = f.read()
        content = content.replace("<!--HEADER-->", header)
        content = content.replace("<!--FOOTER-->", footer)
        content = content.replace("<!--SERVICES-GRID-->", services_grid)
        content = content.replace('id="admin-projects"></div>', 'id="admin-projects">' + db_projects_html + '</div>')
        content = content.replace("<!--FAQ-ITEMS-->", faq_items)
        content = content.replace("<!--FAQ-PREVIEW-->", faq_preview)
        with open(os.path.join(DIST, fname), "w", encoding="utf-8") as f:
            f.write(with_theme(content))
        print(f"  built {fname}")

    # Service pages
    for s in SERVICES:
        content = render_service_page(service_template, s)
        content = content.replace("<!--HEADER-->", header)
        content = content.replace("<!--FOOTER-->", footer)
        with open(os.path.join(DIST, s["slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(with_theme(content))
        print(f"  built {s['slug']}.html")

    # Assets
    shutil.copytree(ASSETS, os.path.join(DIST, "assets"))
    print("  copied assets/")
    # Admin-uploaded project photographs (if any)
    proj_images = os.path.join(os.path.dirname(DB_PATH), "project-images")
    if os.path.isdir(proj_images) and os.listdir(proj_images):
        dest = os.path.join(DIST, "assets", "images", "projects")
        os.makedirs(dest, exist_ok=True)
        for name in os.listdir(proj_images):
            src = os.path.join(proj_images, name)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(dest, name))

    # robots.txt
    robots = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin.html\n"
        "\n"
        f"Sitemap: {BASE_URL}/sitemap.xml\n"
    )
    with open(os.path.join(DIST, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(robots)

    # sitemap.xml (exclude admin + 404)
    sitemap_pages = [
        "index.html", "about.html", "services.html", "projects.html",
        "process.html", "why-choose-us.html", "faq.html", "quote.html",
        "contact.html", "location.html", "privacy.html", "terms.html",
    ] + [s["slug"] + ".html" for s in SERVICES]
    urls = "\n".join(
        f"  <url><loc>{BASE_URL}/{p}</loc><lastmod>{LASTMOD}</lastmod><changefreq>monthly</changefreq><priority>0.8</priority></url>"
        for p in sitemap_pages
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + urls + "\n</urlset>\n"
    )
    with open(os.path.join(DIST, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap)

    print(f"Done. {len(page_files) + len(SERVICES)} pages written to dist/")

if __name__ == "__main__":
    main()
