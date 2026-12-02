"""SQLite layer for NEXORA WEB — schema, tiny helpers, starter (sample) content."""
import os
import re
import sqlite3
from datetime import datetime

from flask import g

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "instance", "nexora.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
  client TEXT, category TEXT, year TEXT, summary TEXT, body TEXT, cover TEXT, link TEXT,
  featured INTEGER DEFAULT 1, sort INTEGER DEFAULT 100, sample INTEGER DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS services (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
  tagline TEXT, summary TEXT, body TEXT, features TEXT, sort INTEGER DEFAULT 100, sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
  tag TEXT, excerpt TEXT, body TEXT, cover TEXT, published INTEGER DEFAULT 1, sample INTEGER DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS clients (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, logo TEXT, url TEXT,
  sort INTEGER DEFAULT 100, sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT, phone TEXT, service TEXT,
  budget TEXT, message TEXT, ip TEXT, is_read INTEGER DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT, rating INTEGER NOT NULL,
  category TEXT NOT NULL, message TEXT NOT NULL, ip TEXT,
  is_read INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS stats (day TEXT, path TEXT, hits INTEGER DEFAULT 0, PRIMARY KEY (day, path));
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(_=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def slugify(text):
    text = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return text or "item"


def unique_slug(table, text, exclude_id=None):
    base = slugify(text)
    slug, n = base, 2
    while True:
        row = query(f"SELECT id FROM {table} WHERE slug=?", (slug,), one=True)
        if not row or (exclude_id and row["id"] == exclude_id):
            return slug
        slug, n = f"{base}-{n}", n + 1


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Starter content. Everything marked sample=1 is DEMO ONLY — replace it from
# the admin panel (or press "Remove all sample content" on the dashboard).
# ---------------------------------------------------------------------------
PROJECTS = [
    ("Concept: Jewellery Store", "aurelio-jewels", "", "E-commerce", "2026",
     "Self-initiated concept exploring an elegant online jewellery shop.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nExplore a calm visual identity, clear product photography, and an easy path from browsing to checkout.\n\n## What this concept demonstrates\n- A consistent colour and type system\n- Mobile-first product pages\n- A sample storefront layout and shopping flow",
     "img/work/aurelio-jewels.jpg"),
    ("Concept: Natural Skincare Shop", "kaveri-naturals", "", "E-commerce", "2026",
     "Self-initiated concept for a small-batch skincare shop.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nMake product details easy to scan, with ingredients and usage information easy to find.\n\n## What this concept demonstrates\n- Clear product information hierarchy\n- A mobile-friendly shop layout\n- A sample checkout journey",
     "img/work/kaveri-naturals.jpg"),
    ("Concept: Fitness Studio Website", "pulse-studio", "", "Websites", "2026",
     "Self-initiated concept showing class information and a simple booking flow.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nHelp visitors understand class options, schedules, and how to ask about joining.\n\n## What this concept demonstrates\n- Clear class and schedule sections\n- A prominent enquiry action\n- A bright, mobile-friendly visual direction",
     "img/work/pulse-studio.jpg"),
    ("Concept: Online Learning Portal", "orbit-academy", "", "Web Apps", "2026",
     "Self-initiated concept for a learning platform and course dashboard.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nShow how a learner might browse lessons and see course progress in one place.\n\n## What this concept demonstrates\n- Course and lesson navigation\n- A sample learner dashboard\n- A considered layout for future student tools",
     "img/work/orbit-academy.jpg"),
    ("Concept: Café Menu Website", "saffron-cafe", "", "Websites", "2026",
     "Self-initiated café concept focused on menus, location, and enquiries.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nMake it easy to scan a sample menu, find the café, and learn how to get in touch.\n\n## What this concept demonstrates\n- A readable menu layout\n- Location and opening information placement\n- A phone-friendly page structure",
     "img/work/saffron-cafe.jpg"),
    ("Concept: Clinic Website", "lumen-dental", "", "Websites", "2026",
     "Self-initiated clinic concept with clear service and appointment information.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nUse calm design and plain language to help visitors find service and appointment details.\n\n## What this concept demonstrates\n- Clear service information\n- A sample appointment enquiry action\n- Accessible, mobile-friendly content structure",
     "img/work/lumen-dental.jpg"),
    ("Concept: Property Listing Website", "nova-homes", "", "Web Apps", "2026",
     "Self-initiated property concept with sample listings and search controls.",
     "This is a self-initiated concept project with a fictional brief. No client commissioned this work.\n\n## Concept direction\nExplore a way to browse sample properties and narrow results by a few useful details.\n\n## What this concept demonstrates\n- A sample property listing layout\n- Search and filter interface ideas\n- A clear property enquiry path",
     "img/work/nova-homes.jpg"),
]

SERVICES = [
    ("Website Design & Development", "website-design",
     "Fast, beautiful websites that turn visitors into customers.",
     "Custom, responsive websites designed around your goals — not a template with your logo on it.",
     "Your website is your hardest-working team member. We design it to load fast, read clearly on any phone and make the next step obvious.\n\n## How we work\nWe start with your customers and your goals, sketch the structure, design the key pages, then build and test everything before launch.\n\n## Good for\nBusinesses, studios, clinics, restaurants, consultants and anyone who needs a professional home online.",
     "Custom design, no generic templates\nMobile-first and fast\nEditable content (you stay in control)\nSEO-ready structure\nContact forms and WhatsApp links\nLaunch support and handover"),
    ("Web Apps & Dashboards", "web-applications",
     "Custom tools that run your business online.",
     "Booking systems, customer portals, admin panels and dashboards built to fit the way you actually work.",
     "When a spreadsheet and a group chat are no longer enough, a small custom app can save hours every week.\n\n## Examples\n- Booking and appointment systems\n- Customer or student portals\n- Inventory, order and invoice tools\n- Internal dashboards and reports",
     "Database-backed and fully dynamic\nSecure logins and roles\nAdmin panel for your team\nReports and CSV export\nAPI and payment integrations\nDocumentation and training"),
    ("Branding & Identity", "branding-identity",
     "A brand people recognise and remember.",
     "Logo, colour, typography and guidelines that make every touchpoint look like one confident company.",
     "Branding is the sum of every impression — your logo, your colours, your tone, your packaging, your site.\n\n## What you get\nA logo family, colour and type system, and a short guide so anyone who works with you can keep things consistent.",
     "Logo and mark design\nColour and typography system\nSocial media templates\nStationery and packaging direction\nBrand guidelines document\nSource files you own"),
    ("SEO & Growth", "growth-seo",
     "Be found, then be chosen.",
     "Technical and local SEO, analytics and content that bring the right people to your site.",
     "Great sites still need to be found. We fix the foundations first, then build momentum.\n\n## What we look at\n- Speed, structure and indexing\n- Local search and your Google Business profile\n- Content that answers real questions\n- Analytics so you can see what works",
     "Technical SEO audit\nLocal SEO set-up\nAnalytics and goal tracking\nContent plan\nMonthly progress report\nConversion improvements"),
    ("E-commerce", "ecommerce",
     "Online stores that are simple to run.",
     "Product catalogues, secure checkout and order management without the headaches.",
     "Selling online should feel as natural as selling in person. We build stores that are quick for customers and easy for you to manage.\n\n## Includes\nProduct pages, cart and checkout, payment gateway set-up, shipping options and order emails.",
     "Product catalogue and variants\nSecure payment gateway\nOrder and stock management\nDiscount codes\nAbandoned-cart improvements\nTraining for your team"),
    ("Care & Maintenance", "care-plans",
     "We keep it running, safe and fresh.",
     "Updates, backups, security checks and small changes every month, so you never worry about your site.",
     "Launching is the beginning. A care plan keeps your site fast, secure and up to date while you get on with your business.\n\n## Every month\nBackups, updates, uptime checks, small edits and a quick report.",
     "Regular backups\nSecurity and software updates\nUptime monitoring\nSmall content changes\nPerformance checks\nPriority support"),
]

CLIENTS = []  # No client claims until Nexora has real clients.

POSTS = [
    ("What does a small business website actually need?", "small-business-website-basics", "Websites",
     "Skip the bloat. These are the pages and features that earn their place.",
     "A good small-business site is simpler than most people think.\n\n## The essentials\n- **A clear home page.** Say what you do, who it is for and what to do next.\n- **Services or products.** One page each is ideal.\n- **Proof.** Real work, real reviews, real faces.\n- **Easy contact.** A form, a phone number and a WhatsApp link.\n\n## What can wait\nAnimations, mega menus and ten pages of filler. Launch the useful version, then improve it with real feedback."),
    ("Branding is more than a logo", "branding-is-more-than-a-logo", "Branding",
     "A logo is one part of a system. Here is the rest.",
     "A logo is the signature on the letter, not the letter.\n\n## What a brand really includes\n- **Voice:** how you write and speak\n- **Colour and type:** the look people recognise from across a room\n- **Consistency:** the same feeling on your site, your invoices and your packaging\n\nStart with who you serve and what you promise them. The visuals follow from there."),
    ("Five quick wins for local SEO", "quick-wins-local-seo", "Growth",
     "Small changes that help nearby customers find you.",
     "Local search is often the cheapest growth channel.\n\n## Try these first\n1. Claim and complete your Google Business profile.\n2. Keep your name, address and phone identical everywhere.\n3. Add real photos regularly.\n4. Ask happy customers for reviews, and reply to each one.\n5. Give every service its own page on your website.\n\nNone of these need a big budget, only consistency."),
]


def init_db(app):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    # Remove seeded fictional clients from older starter databases.
    con.execute("DELETE FROM clients WHERE sample=1")
    con.execute("UPDATE projects SET client='' WHERE sample=1")
    if con.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0 and \
       con.execute("SELECT COUNT(*) FROM settings WHERE key='seeded'").fetchone()[0] == 0:
        for i, (title, slug, client, cat, year, summary, body, cover) in enumerate(PROJECTS):
            con.execute("INSERT INTO projects (title,slug,client,category,year,summary,body,cover,featured,sort,sample)"
                        " VALUES (?,?,?,?,?,?,?,?,1,?,1)", (title, slug, client, cat, year, summary, body, cover, (i + 1) * 10))
        for i, (title, slug, tagline, summary, body, feats) in enumerate(SERVICES):
            con.execute("INSERT INTO services (title,slug,tagline,summary,body,features,sort,sample) VALUES (?,?,?,?,?,?,?,0)",
                        (title, slug, tagline, summary, body, feats, (i + 1) * 10))
        for i, name in enumerate(CLIENTS):
            con.execute("INSERT INTO clients (name,sort,sample) VALUES (?,?,1)", (name, (i + 1) * 10))
        for title, slug, tag, excerpt, body in POSTS:
            con.execute("INSERT INTO posts (title,slug,tag,excerpt,body,published,sample) VALUES (?,?,?,?,?,1,1)",
                        (title, slug, tag, excerpt, body))
        con.execute("INSERT OR REPLACE INTO settings (key,value) VALUES ('seeded','1')")
    # Keep untouched starter portfolio entries honest on older installs too.
    for title, slug, _client, category, year, summary, body, cover in PROJECTS:
        con.execute("UPDATE projects SET title=?,client='',category=?,year=?,summary=?,body=?,cover=? WHERE slug=? AND sample=1",
                    (title, category, year, summary, body, cover, slug))
    con.commit()
    con.close()
