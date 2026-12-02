"""
NEXORA WEB — dynamic multi-page website (Flask + SQLite)

Run:   python app.py        then open  http://127.0.0.1:5000
Admin: http://127.0.0.1:5000/admin
"""
import csv
import hmac
import io
import os
import re
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps
from urllib.parse import quote

from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template, request,
                   send_file, session, url_for)
from markupsafe import Markup, escape
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import config
import database as db
from database import execute, query
from icons_data import ICONS

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=config.MAX_UPLOAD_MB * 1024 * 1024,
    # Keep Python routes and Jinja templates on the same app version when
    # DEBUG is off. Auto-reloading templates alone can call endpoints that a
    # still-running server process has not loaded yet, causing every page to 500.
    TEMPLATES_AUTO_RELOAD=config.DEBUG,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)

# A private key for login cookies, created once and stored in /instance
os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)
_key_file = os.path.join(BASE_DIR, "instance", "secret.key")
if not os.path.exists(_key_file):
    with open(_key_file, "w") as fh:
        fh.write(secrets.token_hex(32))
with open(_key_file) as fh:
    app.secret_key = fh.read().strip()

db.init_db(app)
app.teardown_appcontext(db.close_db)

# ---------------------------------------------------------------------------
# Settings (config.py defaults  +  anything saved in Admin → Settings)
# ---------------------------------------------------------------------------
DEFAULT_TEXT = {
    "hero_title": "We build the digital future your brand deserves",
    "about_text": ("NEXORA WEB is an independent studio that designs and builds websites, brands and growth "
                   "systems for ambitious businesses. We keep things simple, honest and beautifully made."),
    "cta_title": "Begin Your Story Here",
    "seo_description": ("NEXORA WEB — we build digital future. Websites, branding and growth for businesses "
                       "that want to stand out online."),
}

HERO_QUOTES = (
    "Your next big idea deserves a brilliant place online.",
    "Digital experiences made to move your business forward.",
    "Turn bold ideas into beautiful, useful websites.",
    "Strategy, design, and technology—working as one.",
    "Make your first impression impossible to forget.",
    "From a fresh idea to a future-ready website.",
    "Thoughtful websites for businesses going places.",
    "Your ambition deserves more than an ordinary website.",
    "Build trust online before the first hello.",
    "Make every click move your brand forward.",
    "A clearer digital presence starts here.",
    "Design that feels like you. Technology that works for you.",
    "Give your business a home on the internet to grow into.",
    "Better experiences begin with a better website.",
    "Let's turn your vision into something people can explore.",
)

# (key, label, group, help)
SETTING_FIELDS = [
    ("owner_name", "Your name", "Contact", ""),
    ("email", "Business e-mail", "Contact", "Shown on the site. Visitors can click to write to you."),
    ("phone", "Phone number", "Contact", "Example: +91 98765 43210"),
    ("whatsapp", "WhatsApp number", "Contact", "Digits only with country code, e.g. 919876543210"),
    ("address", "Address / city", "Contact", ""),
    ("hours", "Working hours", "Contact", ""),
    ("map_embed", "Google Maps embed link", "Contact", "Maps → Share → Embed a map → copy the URL inside src=\"...\""),
    ("booking_link", "Booking link (Calendly etc.)", "Contact", "Optional — adds a 'Book a call' button"),
    ("founded_year", "Founded year", "Contact", "Shows as “Est. 2026”"),
    ("instagram", "Instagram link", "Social", ""),
    ("facebook", "Facebook link", "Social", ""),
    ("twitter", "X / Twitter link", "Social", ""),
    ("linkedin", "LinkedIn link", "Social", ""),
    ("github", "GitHub link", "Social", ""),
    ("youtube", "YouTube link", "Social", ""),
    ("hero_title", "Home page headline", "Website text", ""),
    ("about_text", "Short about text (home page)", "Website text", ""),
    ("cta_title", "Contact banner title", "Website text", ""),
    ("seo_description", "Search-engine description", "Website text", "One or two sentences Google may show under your link"),
]
LONG_FIELDS = {"about_text", "seo_description"}


def get_settings():
    if "settings" not in g:
        s = dict(DEFAULT_TEXT)
        s.update({k: str(v) for k, v in config.CONTACT.items()})
        for row in query("SELECT key, value FROM settings WHERE key LIKE 's:%'"):
            s[row["key"][2:]] = row["value"] or ""
        g.settings = s
    return g.settings


def wa_link(text=""):
    num = re.sub(r"\D", "", get_settings().get("whatsapp", ""))
    if not num or len(num) < 8 or "00000" in num:      # empty or still the example number
        return ""
    return f"https://wa.me/{num}" + (f"?text={quote(text)}" if text else "")


def icon(name, cls="ico"):
    inner = ICONS.get(name, "")
    return Markup(f'<svg class="{cls}" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true" focusable="false">{inner}</svg>')


SOCIALS = [("instagram", "Instagram", "instagram"), ("facebook", "Facebook", "facebook"),
           ("twitter", "X (Twitter)", "twitter-x"), ("linkedin", "LinkedIn", "linkedin"),
           ("github", "GitHub", "github"), ("youtube", "YouTube", "youtube")]


@app.context_processor
def inject_globals():
    s = get_settings()
    return dict(
        site=s, SITE_NAME=config.SITE_NAME, TAGLINE=config.TAGLINE, year=datetime.now().year,
        hero_quotes=[s.get("hero_title") or DEFAULT_TEXT["hero_title"], *HERO_QUOTES],
        csrf_token=csrf_token, icon=icon, wa_link=wa_link, wa=wa_link(), lead_budgets=config.BUDGET_OPTIONS,
        socials=[(lbl, s[k], ic) for k, lbl, ic in SOCIALS if s.get(k)],
        footer_services=query("SELECT title, slug FROM services ORDER BY sort, id"),
        is_admin=session.get("admin", False),
        unread_count=lambda: query("SELECT COUNT(*) c FROM messages WHERE is_read=0", one=True)["c"],
    )


# ---------------------------------------------------------------------------
# Template helpers
# ---------------------------------------------------------------------------
@app.template_filter("img")
def img_url(path):
    return url_for("static", filename=path) if path else ""


@app.template_filter("body")
def render_body(text):
    """Tiny, safe formatter: ## headings, - bullets, 1. lists, **bold**, *italic*, [text](https://link)."""
    if not text:
        return Markup("")

    def inline(s):
        s = str(escape(s))
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"<em>\1</em>", s)
        s = re.sub(r"\[([^\]]+)\]\(((?:https?://|mailto:|/)[^\s)]+)\)", r'<a href="\2" rel="noopener">\1</a>', s)
        return s

    html, para, items, kind = [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            html.append("<p>" + " ".join(para) + "</p>")
        if items:
            html.append(f"<{kind}>" + "".join(f"<li>{i}</li>" for i in items) + f"</{kind}>")
        para, items, kind = [], [], None

    for line in str(text).replace("\r", "").split("\n"):
        t = line.strip()
        if not t:
            flush()
        elif t.startswith("### "):
            flush(); html.append(f"<h3>{inline(t[4:])}</h3>")
        elif t.startswith("## "):
            flush(); html.append(f"<h2>{inline(t[3:])}</h2>")
        elif re.match(r"^[-*] ", t):
            if kind != "ul":
                flush(); kind = "ul"
            items.append(inline(t[2:]))
        elif re.match(r"^\d+[.)] ", t):
            if kind != "ol":
                flush(); kind = "ol"
            items.append(inline(re.sub(r"^\d+[.)] ", "", t)))
        else:
            if items:
                flush()
            para.append(inline(t))
    flush()
    return Markup("".join(html))


@app.template_filter("pretty_date")
def pretty_date(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return value or ""


@app.template_filter("lines")
def lines_filter(text):
    return [l.strip() for l in (text or "").splitlines() if l.strip()]


# ---------------------------------------------------------------------------
# Security basics: CSRF token on every POST, small rate limiter, safe headers
# ---------------------------------------------------------------------------
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


@app.before_request
def csrf_protect():
    if request.method == "POST":
        sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token") or ""
        if not hmac.compare_digest(sent, session.get("_csrf", "-")):
            abort(400, "This form has expired. Please go back, refresh the page and try again.")


_hits = {}


def rate_limited(bucket, limit, seconds):
    now_ = time.time()
    key = (bucket, request.remote_addr)
    _hits[key] = [t for t in _hits.get(key, []) if now_ - t < seconds]
    if len(_hits[key]) >= limit:
        return True
    _hits[key].append(now_)
    return False


@app.after_request
def after(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    # tiny privacy-friendly page-view counter for the admin dashboard
    p = request.path
    if (request.method == "GET" and resp.status_code == 200 and resp.mimetype == "text/html"
            and not p.startswith(("/admin", "/static")) and not session.get("admin")):
        try:
            day = datetime.now().strftime("%Y-%m-%d")
            con = db.get_db()
            con.execute("INSERT OR IGNORE INTO stats (day, path, hits) VALUES (?,?,0)", (day, p))
            con.execute("UPDATE stats SET hits = hits + 1 WHERE day=? AND path=?", (day, p))
            con.commit()
        except Exception:
            pass
    if request.endpoint in ("static",) or p.startswith("/static"):
        resp.headers.setdefault("Cache-Control", "public, max-age=3600")
    return resp


# ---------------------------------------------------------------------------
# PUBLIC PAGES
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    projects = query("SELECT * FROM projects WHERE featured=1 ORDER BY sort, id")
    n = len(projects)
    ctx = dict(
        showcase=projects[:2], tall=projects[2:5],
        case=(projects[5] if n > 5 else (projects[-1] if n else None)),
        band=(projects[6] if n > 6 else (projects[0] if n else None)),
        services=query("SELECT * FROM services ORDER BY sort, id"),
        clients=query("SELECT * FROM clients ORDER BY sort, id"),
    )
    return render_template("index.html", **ctx)


@app.route("/about")
def about():
    return render_template("about.html", clients=query("SELECT * FROM clients ORDER BY sort, id"))


@app.route("/terms-and-conditions")
def terms_and_conditions():
    return render_template("terms.html")


@app.route("/services")
def services():
    return render_template("services.html", services=query("SELECT * FROM services ORDER BY sort, id"))


@app.route("/services/<slug>")
def service_detail(slug):
    s = query("SELECT * FROM services WHERE slug=?", (slug,), one=True) or abort(404)
    others = query("SELECT title, slug FROM services WHERE id!=? ORDER BY sort, id", (s["id"],))
    related = query("SELECT * FROM projects ORDER BY sort, id LIMIT 3")
    return render_template("service_detail.html", s=s, others=others, related=related)


@app.route("/work")
def work():
    cat = request.args.get("cat", "").strip()
    cats = [r["category"] for r in query("SELECT DISTINCT category FROM projects WHERE category != '' ORDER BY category")]
    if cat in cats:
        rows = query("SELECT * FROM projects WHERE category=? ORDER BY sort, id", (cat,))
    else:
        cat, rows = "", query("SELECT * FROM projects ORDER BY sort, id")
    return render_template("work.html", projects=rows, cats=cats, active=cat)


@app.route("/work/<slug>")
def project_detail(slug):
    p = query("SELECT * FROM projects WHERE slug=?", (slug,), one=True) or abort(404)
    nxt = query("SELECT * FROM projects WHERE (sort > ? OR (sort = ? AND id > ?)) ORDER BY sort, id LIMIT 1",
                (p["sort"], p["sort"], p["id"]), one=True) or query("SELECT * FROM projects ORDER BY sort, id LIMIT 1", one=True)
    return render_template("project_detail.html", p=p, nxt=nxt)


@app.route("/journal")
def journal():
    return render_template("journal.html", posts=query("SELECT * FROM posts WHERE published=1 ORDER BY created_at DESC, id DESC"))


@app.route("/journal/<slug>")
def post_detail(slug):
    p = query("SELECT * FROM posts WHERE slug=? AND published=1", (slug,), one=True) or abort(404)
    more = query("SELECT * FROM posts WHERE published=1 AND id!=? ORDER BY created_at DESC LIMIT 2", (p["id"],))
    return render_template("post_detail.html", p=p, more=more)


@app.route("/contact")
def contact():
    return render_template("contact.html", services=query("SELECT title FROM services ORDER BY sort, id"),
                           budgets=config.BUDGET_OPTIONS, ts=int(time.time()),
                           pre_service=request.args.get("service", ""))


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def notify_email(m):
    cfg = config.EMAIL_NOTIFY
    if not cfg.get("enabled"):
        return

    def send():
        try:
            msg = EmailMessage()
            msg["Subject"] = f"New enquiry from {m['name']} — {config.SITE_NAME}"
            msg["From"] = cfg["username"]
            msg["To"] = cfg["send_to"]
            msg["Reply-To"] = m["email"]
            msg.set_content(f"Name: {m['name']}\nEmail: {m['email']}\nPhone: {m['phone']}\n"
                            f"Service: {m['service']}\nBudget: {m['budget']}\n\n{m['message']}\n")
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as smtp:
                smtp.starttls()
                smtp.login(cfg["username"], cfg["password"])
                smtp.send_message(msg)
        except Exception as exc:  # never break the website because mail failed
            print("[e-mail notify failed]", exc)
    threading.Thread(target=send, daemon=True).start()


@app.route("/contact", methods=["POST"])
def contact_post():
    f = request.form
    wants_json = "application/json" in request.headers.get("Accept", "")
    m = {k: f.get(k, "").strip() for k in ("name", "email", "phone", "service", "budget", "message")}
    m["name"], m["email"], m["phone"] = m["name"][:80], m["email"][:120], m["phone"][:30]
    m["service"], m["budget"], m["message"] = m["service"][:80], m["budget"][:60], m["message"][:3000]

    def reply(ok, text, code=200):
        if wants_json:
            return jsonify(ok=ok, message=text, whatsapp=wa_link(f"Hi, I'm {m['name']}. I just sent an enquiry on your website.") if ok else ""), code
        flash(text, "ok" if ok else "error")
        return redirect(url_for("contact") + "#form")

    if f.get("website"):                                   # honeypot: bots fill this in
        return reply(True, "Thank you!")
    if len(m["name"]) < 2:
        return reply(False, "Please tell us your name.", 400)
    if not EMAIL_RE.match(m["email"]):
        return reply(False, "That e-mail address doesn't look right.", 400)
    if len(m["message"]) < 10:
        return reply(False, "Please write a few words about your project (at least 10 characters).", 400)
    try:
        if time.time() - int(f.get("ts", "0")) < 3:        # submitted impossibly fast = bot
            return reply(True, "Thank you!")
    except ValueError:
        pass
    if rate_limited("contact", 5, 3600):
        return reply(False, "You've sent several messages already. Please try again a little later.", 429)

    execute("INSERT INTO messages (name,email,phone,service,budget,message,ip,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (m["name"], m["email"], m["phone"], m["service"], m["budget"], m["message"], request.remote_addr, db.now()))
    notify_email(m)
    return reply(True, f"Thank you, {m['name'].split()[0]} — your message is in. We'll reply soon.")


@app.route("/feedback")
def feedback_page():
    return render_template("feedback.html")


@app.route("/feedback", methods=["POST"])
def feedback_post():
    f = request.form
    rating = f.get("rating", type=int)
    category = f.get("category", "").strip()[:40]
    message = f.get("message", "").strip()[:1200]
    wants_json = "application/json" in request.headers.get("Accept", "")

    def reply(ok, text, code=200):
        if wants_json:
            return jsonify(ok=ok, message=text), code
        return redirect(url_for("feedback_page", status="sent" if ok else "error"))

    if f.get("website"):
        return reply(True, "Thanks for the feedback!")
    if rating not in range(1, 6) or category not in ("Site feedback", "Project question", "Other") or len(message) < 4:
        return reply(False, "Choose a rating and write at least four characters.", 400)
    if rate_limited("feedback", 5, 3600):
        return reply(False, "Please try again a little later.", 429)
    execute("INSERT INTO feedback (rating,category,message,ip,created_at) VALUES (?,?,?,?,?)",
            (rating, category, message, request.remote_addr, db.now()))
    return reply(True, "Thanks! Your feedback has been sent to Nexora.")


@app.route("/chat-lead", methods=["POST"])
def chat_lead_post():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:80]
    service = str(data.get("service", "")).strip()[:80]
    budget = str(data.get("budget", "")).strip()[:60]
    language = str(data.get("language", "en")).strip().lower()
    if language not in ("en", "hi", "mr"):
        language = "en"
    allowed_services = {"Business website", "Online store", "Learning platform", "Something else"}
    if len(name) < 2 or service not in allowed_services or budget not in config.BUDGET_OPTIONS:
        return jsonify(ok=False, message="Please fill in your name, project type, and budget."), 400
    if rate_limited("chat-lead", 5, 3600):
        return jsonify(ok=False, message="Please try again a little later."), 429
    language_name = {"en": "English", "hi": "Hindi", "mr": "Marathi"}[language]
    message = f"Captured by Nexora helper. Visitor language: {language_name}. The visitor shared their name, project type, and budget. Email and phone were not provided."
    execute("INSERT INTO messages (name,email,phone,service,budget,message,ip,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (name, "", "", service, budget, message, request.remote_addr, db.now()))
    translated_service = {
        "hi": {"Business website": "बिज़नेस वेबसाइट", "Online store": "ऑनलाइन स्टोर", "Learning platform": "लर्निंग प्लेटफ़ॉर्म", "Something else": "कुछ और"},
        "mr": {"Business website": "व्यवसायाची वेबसाइट", "Online store": "ऑनलाइन दुकान", "Learning platform": "शिक्षण प्लॅटफॉर्म", "Something else": "काहीतरी वेगळे"},
    }
    service_label = translated_service.get(language, {}).get(service, service.lower())
    handoff = {
        "en": f"Hi Nexora, I’m {name}. I’m interested in a {service.lower()}. My budget range is {budget}. Can we discuss next steps?",
        "hi": f"नमस्ते Nexora, मेरा नाम {name} है। मुझे {service_label} में रुचि है। मेरा बजट {budget} है। क्या हम आगे की बात कर सकते हैं?",
        "mr": f"नमस्कार Nexora, माझे नाव {name} आहे. मला {service_label} हवी आहे. माझे बजेट {budget} आहे. पुढील माहितीबद्दल बोलूया का?",
    }[language]
    return jsonify(ok=True, message=f"Thanks, {name.split()[0]} — your project details are with Nexora.",
                   whatsapp=wa_link(handoff), contact=url_for("contact", service=service))


@app.route("/sitemap.xml")
def sitemap():
    base = request.url_root.rstrip("/")
    urls = [url_for("home"), url_for("about"), url_for("services"), url_for("work"), url_for("journal"),
            url_for("contact"), url_for("feedback_page"), url_for("terms_and_conditions")]
    urls += [url_for("service_detail", slug=r["slug"]) for r in query("SELECT slug FROM services")]
    urls += [url_for("project_detail", slug=r["slug"]) for r in query("SELECT slug FROM projects")]
    urls += [url_for("post_detail", slug=r["slug"]) for r in query("SELECT slug FROM posts WHERE published=1")]
    xml = "".join(f"<url><loc>{base}{u}</loc></url>" for u in urls)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml}</urlset>',
                    mimetype="application/xml")


@app.route("/robots.txt")
def robots():
    return Response(f"User-agent: *\nDisallow: /admin\nSitemap: {request.url_root}sitemap.xml\n", mimetype="text/plain")


@app.route("/manifest.webmanifest")
def manifest():
    return jsonify(name=config.SITE_NAME, short_name="Nexora", start_url="/", display="standalone",
                   background_color="#000000", theme_color="#000000",
                   icons=[{"src": url_for("static", filename="img/logo/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                          {"src": url_for("static", filename="img/logo/icon-512.png"), "sizes": "512x512", "type": "image/png"}])


@app.route("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="img/logo/favicon.ico"))


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, title="This page wandered off.",
                           text="The page you're looking for doesn't exist or has moved."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, title="Something didn't go through.",
                           text=getattr(e, "description", "Bad request.")), 400


@app.errorhandler(413)
def too_big(_):
    return render_template("error.html", code=413, title="That file is too large.",
                           text=f"Please upload a file smaller than {config.MAX_UPLOAD_MB} MB."), 413


@app.errorhandler(500)
def server_error(_):
    return render_template("error.html", code=500, title="Something broke on our side.",
                           text="We've logged it. Please try again in a moment."), 500


# ---------------------------------------------------------------------------
# ADMIN PANEL
# ---------------------------------------------------------------------------
def F(name, label, typ="text", **kw):
    return dict(name=name, label=label, type=typ, **kw)


CATEGORIES = ["Websites", "Branding", "Growth", "Web Apps", "Other"]

ENTITIES = {
    "projects": dict(
        table="projects", label="Projects", one="Project", order="sort, id", cols=["title", "category", "year", "featured"],
        public=lambda r: url_for("project_detail", slug=r["slug"]),
        fields=[F("title", "Project title", req=True), F("slug", "URL name", help="Leave empty to create from the title."),
                F("client", "Client name"), F("category", "Category", "select", choices=CATEGORIES),
                F("year", "Year"), F("summary", "One-line summary", "textarea", rows=2),
                F("body", "Case study text", "textarea", rows=12, help="Use ## for headings, - for bullet points, **bold**."),
                F("cover", "Cover image", "image", help="JPG / PNG / WEBP. Landscape 4:3 (e.g. 1200×900) looks best."),
                F("link", "Live website link"), F("featured", "Show on the home page", "check"),
                F("sort", "Order (small number = first)", "number")]),
    "services": dict(
        table="services", label="Services", one="Service", order="sort, id", cols=["title", "tagline"],
        public=lambda r: url_for("service_detail", slug=r["slug"]),
        fields=[F("title", "Service name", req=True), F("slug", "URL name"), F("tagline", "Short tagline"),
                F("summary", "Summary (shown in lists)", "textarea", rows=2),
                F("body", "Full description", "textarea", rows=10), F("features", "What's included (one per line)", "textarea", rows=7),
                F("sort", "Order (small number = first)", "number")]),
    "posts": dict(
        table="posts", label="Journal posts", one="Post", order="created_at DESC, id DESC", cols=["title", "tag", "published"],
        public=lambda r: url_for("post_detail", slug=r["slug"]),
        fields=[F("title", "Title", req=True), F("slug", "URL name"), F("tag", "Topic tag"),
                F("excerpt", "Short intro", "textarea", rows=2), F("body", "Article text", "textarea", rows=14),
                F("cover", "Cover image (optional)", "image"), F("published", "Published (visible on the site)", "check")]),
    "clients": dict(
        table="clients", label="Clients", one="Client", order="sort, id", cols=["name", "url"], public=None,
        fields=[F("name", "Client name", req=True), F("logo", "Logo (optional, white/transparent PNG works best)", "image"),
                F("url", "Website link"), F("sort", "Order (small number = first)", "number")]),
}


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("admin"):
            return redirect(url_for("admin_login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def check_password(pw):
    row = query("SELECT value FROM settings WHERE key='admin_password_hash'", one=True)
    if row:
        return check_password_hash(row["value"], pw)
    return hmac.compare_digest(pw.encode(), config.ADMIN_PASSWORD.encode())


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if rate_limited("login", 6, 600):
            flash("Too many attempts. Please wait 10 minutes.", "error")
        elif check_password(request.form.get("password", "")):
            session.clear()
            session["admin"] = True
            session.permanent = True
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/admin") else url_for("admin_dashboard"))
        else:
            flash("Wrong password.", "error")
    return render_template("admin/login.html")


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    s = get_settings()
    placeholder = any(x in (s.get("email", "") + s.get("phone", "") + s.get("instagram", "")) for x in ("example.com", "00000", "yourhandle"))
    default_pw = query("SELECT 1 FROM settings WHERE key='admin_password_hash'", one=True) is None
    samples = sum(query(f"SELECT COUNT(*) c FROM {t} WHERE sample=1", one=True)["c"] for t in ("projects", "clients", "posts"))
    days = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    views = {r["day"]: r["total"] for r in query("SELECT day, SUM(hits) total FROM stats WHERE day >= ? GROUP BY day", (days[0],))}
    series = [(d[5:], views.get(d, 0)) for d in days]
    return render_template(
        "admin/dashboard.html", placeholder=placeholder, default_pw=default_pw, samples=samples, series=series,
        peak=max([v for _, v in series] + [1]),
        counts={k: query(f"SELECT COUNT(*) c FROM {e['table']}", one=True)["c"] for k, e in ENTITIES.items()},
        unread=query("SELECT COUNT(*) c FROM messages WHERE is_read=0", one=True)["c"],
        query_feedback=query("SELECT COUNT(*) c FROM feedback", one=True)["c"],
        total_messages=query("SELECT COUNT(*) c FROM messages", one=True)["c"],
        recent=query("SELECT * FROM messages ORDER BY id DESC LIMIT 5"),
        top=query("SELECT path, SUM(hits) h FROM stats GROUP BY path ORDER BY h DESC LIMIT 6"))


# ---- messages inbox -------------------------------------------------------
@app.route("/admin/messages")
@admin_required
def admin_messages():
    return render_template("admin/messages.html", rows=query("SELECT * FROM messages ORDER BY id DESC"))


@app.route("/admin/messages/<int:mid>")
@admin_required
def admin_message(mid):
    m = query("SELECT * FROM messages WHERE id=?", (mid,), one=True) or abort(404)
    execute("UPDATE messages SET is_read=1 WHERE id=?", (mid,))
    return render_template("admin/message.html", m=m)


@app.route("/admin/messages/<int:mid>/delete", methods=["POST"])
@admin_required
def admin_message_delete(mid):
    execute("DELETE FROM messages WHERE id=?", (mid,))
    flash("Message deleted.", "ok")
    return redirect(url_for("admin_messages"))


@app.route("/admin/messages/export.csv")
@admin_required
def admin_messages_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "date", "name", "email", "phone", "service", "budget", "message"])
    for r in query("SELECT * FROM messages ORDER BY id"):
        w.writerow([r["id"], r["created_at"], r["name"], r["email"], r["phone"], r["service"], r["budget"], r["message"]])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=nexora-messages.csv"})


@app.route("/admin/feedback")
@admin_required
def admin_feedback():
    rows = query("SELECT * FROM feedback ORDER BY id DESC")
    execute("UPDATE feedback SET is_read=1 WHERE is_read=0")
    return render_template("admin/feedback.html", rows=rows)


# ---- generic CRUD for projects / services / posts / clients ---------------
SIGS = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF")


def save_upload(file):
    ext = os.path.splitext(secure_filename(file.filename))[1].lower()
    head = file.stream.read(12)
    file.stream.seek(0)
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif") or not head.startswith(SIGS):
        raise ValueError("Please upload a real JPG, PNG, WEBP or GIF image.")
    name = f"{secrets.token_hex(8)}{ext}"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file.save(os.path.join(UPLOAD_DIR, name))
    return f"uploads/{name}"


def drop_file(path):
    if path and path.startswith("uploads/"):
        try:
            os.remove(os.path.join(BASE_DIR, "static", path))
        except OSError:
            pass


def get_ent(key):
    return ENTITIES.get(key) or abort(404)


@app.route("/admin/<key>")
@admin_required
def admin_list(key):
    ent = get_ent(key)
    return render_template("admin/list.html", key=key, ent=ent, rows=query(f"SELECT * FROM {ent['table']} ORDER BY {ent['order']}"))


@app.route("/admin/<key>/new", methods=["GET", "POST"])
@app.route("/admin/<key>/<int:rid>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit(key, rid=None):
    ent = get_ent(key)
    row = query(f"SELECT * FROM {ent['table']} WHERE id=?", (rid,), one=True) if rid else None
    if rid and not row:
        abort(404)
    row = dict(row) if row else None
    if request.method == "POST":
        data, errors = {}, []
        for f in ent["fields"]:
            n, t = f["name"], f["type"]
            if t == "image":
                old = row[n] if row else ""
                data[n] = old
                up = request.files.get(n)
                try:
                    if up and up.filename:
                        data[n] = save_upload(up)
                        drop_file(old)
                    elif request.form.get(n + "_remove"):
                        data[n] = ""
                        drop_file(old)
                except ValueError as exc:
                    errors.append(str(exc))
            elif t == "check":
                data[n] = 1 if request.form.get(n) else 0
            elif t == "number":
                try:
                    data[n] = int(request.form.get(n, "100") or 100)
                except ValueError:
                    data[n] = 100
            else:
                data[n] = request.form.get(n, "").strip()
            if f.get("req") and not data[n]:
                errors.append(f"“{f['label']}” is required.")
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("admin/form.html", key=key, ent=ent, row=data | ({"id": rid} if rid else {}))
        if "slug" in data:
            data["slug"] = db.unique_slug(ent["table"], data["slug"] or data["title"], rid)
        data["sample"] = 0                                  # once you save it, it's no longer "sample"
        cols = list(data)
        if rid:
            execute(f"UPDATE {ent['table']} SET " + ",".join(f"{c}=?" for c in cols) + " WHERE id=?", [data[c] for c in cols] + [rid])
        else:
            execute(f"INSERT INTO {ent['table']} (" + ",".join(cols) + ") VALUES (" + ",".join("?" * len(cols)) + ")", [data[c] for c in cols])
        flash(f"{ent['one']} saved.", "ok")
        return redirect(url_for("admin_list", key=key))
    return render_template("admin/form.html", key=key, ent=ent, row=row)


@app.route("/admin/<key>/<int:rid>/delete", methods=["POST"])
@admin_required
def admin_delete(key, rid):
    ent = get_ent(key)
    row = query(f"SELECT * FROM {ent['table']} WHERE id=?", (rid,), one=True) or abort(404)
    for f in ent["fields"]:
        if f["type"] == "image":
            drop_file(row[f["name"]])
    execute(f"DELETE FROM {ent['table']} WHERE id=?", (rid,))
    flash(f"{ent['one']} deleted.", "ok")
    return redirect(url_for("admin_list", key=key))


@app.route("/admin/clear-samples", methods=["POST"])
@admin_required
def admin_clear_samples():
    for t in ("projects", "clients", "posts"):
        execute(f"DELETE FROM {t} WHERE sample=1")
    flash("Sample projects, clients and posts removed. Add your own real work from the menu.", "ok")
    return redirect(url_for("admin_dashboard"))


# ---- settings, security, backup --------------------------------------------
@app.route("/admin/settings", methods=["GET", "POST"])
@admin_required
def admin_settings():
    if request.method == "POST":
        if request.form.get("reset"):
            execute("DELETE FROM settings WHERE key LIKE 's:%'")
            flash("Settings reset to the values in config.py.", "ok")
        else:
            for key, *_ in SETTING_FIELDS:
                execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("s:" + key, request.form.get(key, "").strip()))
            flash("Settings saved — your site is updated.", "ok")
        return redirect(url_for("admin_settings"))
    groups = {}
    for key, label, group, help_ in SETTING_FIELDS:
        groups.setdefault(group, []).append(dict(key=key, label=label, help=help_, long=key in LONG_FIELDS))
    return render_template("admin/settings.html", groups=groups, values=get_settings())


@app.route("/admin/security", methods=["GET", "POST"])
@admin_required
def admin_security():
    if request.method == "POST":
        old, new, again = (request.form.get(k, "") for k in ("old", "new", "again"))
        if not check_password(old):
            flash("Current password is wrong.", "error")
        elif len(new) < 8:
            flash("New password must be at least 8 characters.", "error")
        elif new != again:
            flash("The two new passwords don't match.", "error")
        else:
            execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_password_hash', ?)", (generate_password_hash(new),))
            flash("Password changed.", "ok")
            return redirect(url_for("admin_security"))
    return render_template("admin/security.html")


@app.route("/admin/backup")
@admin_required
def admin_backup():
    return send_file(db.DB_PATH, as_attachment=True, download_name=f"nexora-backup-{datetime.now():%Y%m%d-%H%M}.db")


if __name__ == "__main__":
    print(f"\n  {config.SITE_NAME} is running  ->  http://{config.HOST}:{config.PORT}")
    print(f"  Admin panel                ->  http://{config.HOST}:{config.PORT}/admin\n  (press Ctrl+C to stop)\n")
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
