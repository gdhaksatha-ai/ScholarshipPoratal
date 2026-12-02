import html as _html
import json
import os
import re
import secrets
import sqlite3
import threading
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import otp
from eligibility import check_eligibility, deadline_passed, split_list

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("PORTAL_DB", os.path.join(BASE_DIR, "portal.db"))
UPLOAD_DIR = os.environ.get("PORTAL_UPLOADS", os.path.join(BASE_DIR, "uploads"))
ALLOWED_EXT = {"pdf", "jpg", "jpeg", "png"}
MAX_FILE_BYTES = 2 * 1024 * 1024

CATEGORIES = ["General", "OBC", "BC", "MBC", "SC", "ST", "EWS"]
YEARS = ["1st Year", "2nd Year", "2nd Year (Lateral Entry)", "3rd Year", "4th Year", "5th Year"]
GENDERS = ["Male", "Female", "Other"]
COURSES = ["School", "Diploma", "UG", "PG", "PhD"]
STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi",
    "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry", "Other",
]
STATUSES = ["Submitted", "Under Review", "Approved", "Rejected"]

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024


def _load_secret():
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    path = os.path.join(BASE_DIR, ".secret_key")
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(path, "w") as f:
        f.write(key)
    return key


app.secret_key = _load_secret()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


SAMPLE_SCHOLARSHIPS = [
    dict(title="Merit Excellence Scholarship", provider="National Education Trust",
         description="Awarded to high-performing undergraduate and postgraduate students.",
         amount=50000, deadline="2027-03-31", min_percentage=85, max_income=None, max_age=None,
         categories="", genders="", courses="UG,PG", states="", disability_only=0,
         required_docs="Marksheet,ID Proof"),
    dict(title="Post-Matric Scholarship for SC/ST", provider="Ministry of Social Justice",
         description="Financial support for SC/ST students pursuing post-matric education.",
         amount=30000, deadline="2027-02-28", min_percentage=50, max_income=250000, max_age=None,
         categories="SC,ST", genders="", courses="Diploma,UG,PG", states="", disability_only=0,
         required_docs="Marksheet,Caste Certificate,Income Certificate"),
    dict(title="Girl Child Higher Education Grant", provider="Women Empowerment Foundation",
         description="Encourages women to pursue higher education in any stream.",
         amount=40000, deadline="2027-01-31", min_percentage=60, max_income=600000, max_age=30,
         categories="", genders="Female", courses="UG,PG,PhD", states="", disability_only=0,
         required_docs="Marksheet,Income Certificate"),
    dict(title="Tamil Nadu Merit-cum-Means Scholarship", provider="Government of Tamil Nadu",
         description="For economically weaker students domiciled in Tamil Nadu.",
         amount=25000, deadline="2027-02-15", min_percentage=65, max_income=300000, max_age=None,
         categories="", genders="", courses="Diploma,UG", states="Tamil Nadu", disability_only=0,
         required_docs="Marksheet,Income Certificate,Residence Proof"),
    dict(title="Inclusive Education Scholarship", provider="Abilities Foundation",
         description="Supports students with disabilities at any level of study.",
         amount=60000, deadline="2027-04-15", min_percentage=40, max_income=None, max_age=None,
         categories="", genders="", courses="", states="", disability_only=1,
         required_docs="Disability Certificate,Marksheet"),
    dict(title="Rural Talent Scholarship (Closed)", provider="Rural Development Fund",
         description="Sample of an expired scholarship to show the closed state.",
         amount=15000, deadline="2026-06-30", min_percentage=55, max_income=200000, max_age=None,
         categories="", genders="", courses="UG", states="", disability_only=0,
         required_docs="Marksheet"),
]


SAMPLE_DEFAULTS = dict(scheme_category="", official_url="", start_date=None,
                       eligible_years="", min_disability_percent=None)

# Extra fields (category, start date, official site, year, disability %) for the samples above
SAMPLE_EXTRA = {
    "Merit Excellence Scholarship": dict(
        scheme_category="Merit", start_date="2026-10-01", official_url="https://scholarships.gov.in"),
    "Post-Matric Scholarship for SC/ST": dict(
        scheme_category="SC/ST", start_date="2026-09-15", official_url="https://scholarships.gov.in"),
    "Girl Child Higher Education Grant": dict(
        scheme_category="Girl student", start_date="2026-10-15", official_url="https://www.aicte-india.org",
        eligible_years="1st Year,2nd Year (Lateral Entry)"),
    "Tamil Nadu Merit-cum-Means Scholarship": dict(
        scheme_category="State government", start_date="2026-10-01",
        official_url="https://www.tn.gov.in", categories="BC,MBC,SC,ST", eligible_years="1st Year,2nd Year"),
    "Inclusive Education Scholarship": dict(
        scheme_category="Disability", start_date="2026-11-01", official_url="https://www.nsp.gov.in",
        min_disability_percent=40),
    "Rural Talent Scholarship (Closed)": dict(
        scheme_category="Rural", start_date="2026-01-01", official_url="https://example.org"),
}


# Columns added after the first release. Existing databases get them automatically.
MIGRATIONS = {
    "scholarships": {
        "scheme_category": "TEXT NOT NULL DEFAULT ''", "official_url": "TEXT NOT NULL DEFAULT ''",
        "start_date": "TEXT", "eligible_years": "TEXT NOT NULL DEFAULT ''", "min_disability_percent": "REAL",
        "other_conditions": "TEXT NOT NULL DEFAULT ''",
    },
    "profiles": {"current_year": "TEXT", "disability_percent": "REAL"},
    "users": {"mobile": "TEXT"},
}


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        with open(os.path.join(BASE_DIR, "schema.sql")) as f:
            db.executescript(f.read())
        db.executescript(otp.SCHEMA)
        for table, cols in MIGRATIONS.items():
            have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
            for col, ddl in cols.items():
                if col not in have:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        # one account per mobile number (accounts without a number are allowed)
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_mobile ON users(mobile) WHERE mobile IS NOT NULL")
        if not db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
            db.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?,'admin')",
                ("Portal Admin", "admin@portal.com", generate_password_hash(os.environ.get("ADMIN_PASSWORD") or "Admin@123")),
            )
        if not db.execute("SELECT 1 FROM scholarships").fetchone():
            if os.environ.get("PORTAL_SEED") == "demo":  # used by the automated tests
                for s in SAMPLE_SCHOLARSHIPS:
                    s = {**SAMPLE_DEFAULTS, **s, **SAMPLE_EXTRA.get(s["title"], {})}
                    cols = ",".join(s)
                    marks = ",".join("?" for _ in s)
                    db.execute(f"INSERT INTO scholarships ({cols}) VALUES ({marks})", list(s.values()))
            else:
                import seed_real_schemes
                seed_real_schemes.seed(db)
        db.commit()
    os.makedirs(UPLOAD_DIR, exist_ok=True)


# -------------------------------------------------------------------- auth
@app.before_request
def load_user():
    g.user = None
    uid = session.get("user_id")
    if uid:
        g.user = query("SELECT id, name, email, mobile, role FROM users WHERE id=?", (uid,), one=True)
        if g.user is None:
            session.clear()


@app.before_request
def csrf_protect():
    if request.method == "POST":
        token = session.get("csrf_token")
        if not token or token != request.form.get("csrf_token"):
            abort(400, "Invalid or missing CSRF token. Please go back and try again.")


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token
app.jinja_env.globals["split"] = split_list


def login_required(role=None):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if g.user is None:
                flash("Please log in to continue.", "warn")
                return redirect(url_for("login", next=request.path))
            if role and g.user["role"] != role:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_mobile(raw):
    """'+91 98765-43210' -> '9876543210'. Returns None unless it is a valid Indian mobile number."""
    digits = re.sub(r"[\s\-().]", "", raw or "")
    if digits.startswith("+91"):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else None


# ------------------------------------------------- status e-mails (Brevo HTTPS API)
def _mail_sender():
    return os.environ.get("MAIL_FROM") or os.environ.get("BREVO_SENDER") or os.environ.get("SENDER_EMAIL") or ""


def _send_mail_now(to_email, subject, html):
    key, sender = os.environ.get("BREVO_API_KEY", ""), _mail_sender()
    if not (key and sender and to_email):
        return
    body = json.dumps({"sender": {"name": "Smart Scholarship Portal", "email": sender},
                       "to": [{"email": to_email}], "subject": subject, "htmlContent": html}).encode()
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=body, method="POST",
                                 headers={"api-key": key, "content-type": "application/json",
                                          "accept": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except (urllib.error.URLError, OSError):
        pass


def mail_status_change(a, status, remarks):
    """Fire-and-forget e-mail to the student. Silently does nothing when Brevo is not configured."""
    e = _html.escape
    colour = {"Approved": "#1a7f4b", "Rejected": "#b3261e"}.get(status, "#2c5f8a")
    note = f"<p><b>Reviewer remarks:</b> {e(remarks)}</p>" if remarks else ""
    html = (f"<p>Hi {e(a['student_name'])},</p><p>Your application for <b>{e(a['title'])}</b> is now "
            f"<b style='color:{colour}'>{e(status)}</b>.</p>{note}"
            f"<p>Log in to the Smart Scholarship Portal to see the details.</p>")
    threading.Thread(target=_send_mail_now, args=(a["student_email"], f"Your application status: {status}", html),
                     daemon=True).start()


@app.route("/")
def index():
    if g.user:
        return redirect(url_for("admin_dashboard" if g.user["role"] == "admin" else "dashboard"))
    stats = {
        "scholarships": query("SELECT COUNT(*) c FROM scholarships WHERE is_active=1", one=True)["c"],
        "students": query("SELECT COUNT(*) c FROM users WHERE role='student'", one=True)["c"],
        "amount": query("SELECT COALESCE(SUM(amount),0) s FROM scholarships WHERE is_active=1", one=True)["s"],
    }
    quick = [dict(t=s["title"], a=s["amount"], p=s["min_percentage"], i=s["max_income"],
                  c=split_list(s["categories"]), co=split_list(s["courses"]),
                  g=split_list(s["genders"]), st=split_list(s["states"]),
                  d=1 if (s["disability_only"] or s["min_disability_percent"] is not None) else 0)
             for s in query("SELECT * FROM scholarships WHERE is_active=1 AND (deadline>=? OR deadline='')",
                            (date.today().isoformat(),))]
    return render_template("index.html", stats=stats, quick=quick, cats=CATEGORIES,
                           courses=COURSES, genders=GENDERS, states=STATES)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        mobile = normalize_mobile(request.form.get("mobile"))
        pw = request.form.get("password", "")
        errors = []
        if len(name) < 2:
            errors.append("Please enter your full name.")
        if not EMAIL_RE.match(email):
            errors.append("Enter a valid email address.")
        if not mobile:
            errors.append("Enter a valid 10-digit mobile number.")
        if len(pw) < 8:
            errors.append("Password must be at least 8 characters.")
        if pw != request.form.get("confirm", ""):
            errors.append("Passwords do not match.")
        if not errors and query("SELECT 1 FROM users WHERE email=?", (email,), one=True):
            errors.append("An account with this email already exists.")
        if not errors and mobile and query("SELECT 1 FROM users WHERE mobile=?", (mobile,), one=True):
            errors.append("An account with this mobile number already exists.")
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("register.html", form=request.form), 400
        session["reg_pending"] = {"name": name, "email": email, "mobile": mobile,
                                  "pw_hash": generate_password_hash(pw)}
        ok, msg, demo = otp.issue(get_db(), mobile, "register", app.secret_key, email)
        if not ok:
            flash(msg, "error")
            return render_template("register.html", form=request.form), 429
        _flash_demo(demo)
        return redirect(url_for("register_verify"))
    return render_template("register.html", form={})


@app.route("/login", methods=["GET", "POST"])
def login():
    as_admin = request.args.get("as") == "admin"
    if request.method == "POST":
        # One box: an email address or a 10-digit mobile number
        ident = (request.form.get("identifier") or request.form.get("email") or "").strip()
        user = None
        if "@" in ident:
            user = query("SELECT * FROM users WHERE email=?", (ident.lower(),), one=True)
        elif normalize_mobile(ident):
            user = query("SELECT * FROM users WHERE mobile=?", (normalize_mobile(ident),), one=True)
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            if as_admin and user["role"] != "admin":
                flash("This account is not an admin account.", "error")
                return render_template("login.html", as_admin=True), 403
            session.clear()
            session["user_id"] = user["id"]
            nxt = request.args.get("next", "")
            if nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("index"))
        flash("Incorrect email, mobile number or password.", "error")
        return render_template("login.html", as_admin=as_admin), 401
    return render_template("login.html", as_admin=as_admin)


def _flash_demo(code):
    if code:
        flash(f"Demo mode: no SMS is sent. Your OTP is {code}.", "warn")


def _mask(mobile, email=None):
    if otp.sends_email() and email:
        return otp.mask_email(email)
    return f"+91 {mobile[:2]}XXXXXX{mobile[-2:]}"


@app.route("/register/verify", methods=["GET", "POST"])
def register_verify():
    pend = session.get("reg_pending")
    if not pend:
        return redirect(url_for("register"))
    if request.method == "POST":
        if request.form.get("resend"):
            ok, msg, demo = otp.issue(get_db(), pend["mobile"], "register", app.secret_key, pend["email"])
            flash(msg if not ok else "A new OTP has been sent.", "ok" if ok else "error")
            _flash_demo(demo)
            return redirect(url_for("register_verify"))
        ok, msg = otp.verify(get_db(), pend["mobile"], "register", request.form.get("code"), app.secret_key)
        if not ok:
            flash(msg, "error")
            return render_template("otp_verify.html", mobile=_mask(pend["mobile"], pend["email"]), purpose="register",
                                   back=url_for("register")), 400
        if query("SELECT 1 FROM users WHERE email=? OR mobile=?", (pend["email"], pend["mobile"]), one=True):
            session.pop("reg_pending", None)
            flash("An account with this email or mobile number already exists.", "error")
            return redirect(url_for("register"))
        uid = execute("INSERT INTO users (name,email,mobile,password_hash) VALUES (?,?,?,?)",
                      (pend["name"], pend["email"], pend["mobile"], pend["pw_hash"]))
        session.clear()
        session["user_id"] = uid
        flash("Mobile number verified. Complete your profile to see scholarships you qualify for.", "ok")
        return redirect(url_for("profile"))
    return render_template("otp_verify.html", mobile=_mask(pend["mobile"], pend["email"]), purpose="register",
                           back=url_for("register"))


@app.route("/login/otp", methods=["GET", "POST"])
def login_otp():
    if request.method == "POST":
        mobile = normalize_mobile(request.form.get("mobile"))
        user = query("SELECT id, role, email FROM users WHERE mobile=?", (mobile,), one=True) if mobile else None
        if not mobile:
            flash("Enter a valid 10-digit mobile number.", "error")
            return render_template("login_otp.html"), 400
        if not user or user["role"] != "student":
            flash("No student account uses this mobile number. Sign up first.", "error")
            return render_template("login_otp.html"), 404
        ok, msg, demo = otp.issue(get_db(), mobile, "login", app.secret_key, user["email"])
        if not ok:
            flash(msg, "error")
            return render_template("login_otp.html"), 429
        session["login_otp_mobile"] = mobile
        session["login_otp_email"] = user["email"]
        _flash_demo(demo)
        return redirect(url_for("login_otp_verify", next=request.args.get("next", "")))
    return render_template("login_otp.html")


@app.route("/login/otp/verify", methods=["GET", "POST"])
def login_otp_verify():
    mobile = session.get("login_otp_mobile")
    if not mobile:
        return redirect(url_for("login_otp"))
    here = url_for("login_otp_verify", next=request.args.get("next", ""))
    if request.method == "POST":
        if request.form.get("resend"):
            ok, msg, demo = otp.issue(get_db(), mobile, "login", app.secret_key, session.get("login_otp_email"))
            flash(msg if not ok else "A new OTP has been sent.", "ok" if ok else "error")
            _flash_demo(demo)
            return redirect(here)
        ok, msg = otp.verify(get_db(), mobile, "login", request.form.get("code"), app.secret_key)
        if not ok:
            flash(msg, "error")
            return render_template("otp_verify.html", mobile=_mask(mobile, session.get("login_otp_email")), purpose="login",
                                   back=url_for("login_otp")), 400
        user = query("SELECT id FROM users WHERE mobile=? AND role='student'", (mobile,), one=True)
        if not user:
            return redirect(url_for("login_otp"))
        session.clear()
        session["user_id"] = user["id"]
        nxt = request.args.get("next", "")
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for("index"))
    return render_template("otp_verify.html", mobile=_mask(mobile, session.get("login_otp_email")), purpose="login", back=url_for("login_otp"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "ok")
    return redirect(url_for("index"))


# ----------------------------------------------------------------- student
def get_profile(uid):
    return query("SELECT * FROM profiles WHERE user_id=?", (uid,), one=True)


@app.route("/dashboard")
@login_required("student")
def dashboard():
    profile = get_profile(g.user["id"])
    apps_ = query(
        """SELECT a.*, s.title, s.amount FROM applications a
           JOIN scholarships s ON s.id=a.scholarship_id
           WHERE a.student_id=? ORDER BY a.submitted_at DESC""", (g.user["id"],))
    counts = {st: 0 for st in STATUSES}
    for a in apps_:
        counts[a["status"]] += 1
    open_sch = query("SELECT * FROM scholarships WHERE is_active=1 AND (deadline>=? OR deadline='') ORDER BY deadline='', deadline",
                     (date.today().isoformat(),))
    applied = {a["scholarship_id"] for a in apps_}
    matches = []
    for s in open_sch:
        if s["id"] in applied:
            continue
        if check_eligibility(profile, s)["eligible"]:
            matches.append(s)
    return render_template("dashboard.html", profile=profile, applications=apps_[:5],
                           counts=counts, total=len(apps_), matches=matches[:4],
                           match_count=len(matches))


@app.route("/profile", methods=["GET", "POST"])
@login_required("student")
def profile():
    existing = get_profile(g.user["id"])
    if request.method == "POST":
        f = request.form
        errors = []

        def num(key, label, lo, hi, cast=float):
            try:
                v = cast(f.get(key, "").strip())
            except ValueError:
                errors.append(f"{label} must be a number.")
                return None
            if not lo <= v <= hi:
                errors.append(f"{label} must be between {lo} and {hi}.")
            return v

        age = num("age", "Age", 10, 60, int)
        income = num("annual_income", "Annual family income", 0, 100_000_000)
        pct = num("percentage", "Latest percentage", 0, 100)
        gender, category = f.get("gender"), f.get("category")
        course, state = f.get("course"), f.get("state")
        year = f.get("current_year")
        is_dis = 1 if f.get("is_disabled") else 0
        dis_pct = num("disability_percent", "Disability percentage", 1, 100) if is_dis else None
        if year not in YEARS: errors.append("Select your year of study.")
        if gender not in GENDERS: errors.append("Select a gender.")
        if category not in CATEGORIES: errors.append("Select a category.")
        if course not in COURSES: errors.append("Select your course level.")
        if state not in STATES: errors.append("Select your state.")
        mobile = g.user["mobile"]
        if "mobile" in f:  # the form always sends it; absent means "keep the saved one"
            mobile = normalize_mobile(f.get("mobile"))
            if not mobile:
                errors.append("Enter a valid 10-digit mobile number.")
            elif query("SELECT 1 FROM users WHERE mobile=? AND id<>?", (mobile, g.user["id"]), one=True):
                errors.append("This mobile number is already used by another account.")
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("profile.html", p=f, opts=_opts()), 400
        if mobile != g.user["mobile"]:
            execute("UPDATE users SET mobile=? WHERE id=?", (mobile, g.user["id"]))
        vals = (age, gender, category, income, pct, course, year, f.get("institution", "").strip(),
                state, is_dis, dis_pct)
        if existing:
            execute("""UPDATE profiles SET age=?,gender=?,category=?,annual_income=?,percentage=?,
                       course=?,current_year=?,institution=?,state=?,is_disabled=?,disability_percent=?,
                       updated_at=CURRENT_TIMESTAMP WHERE user_id=?""", vals + (g.user["id"],))
        else:
            execute("""INSERT INTO profiles (age,gender,category,annual_income,percentage,course,
                       current_year,institution,state,is_disabled,disability_percent,user_id)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", vals + (g.user["id"],))
        flash("Profile saved.", "ok")
        return redirect(url_for("scholarships"))
    p = dict(existing) if existing else {}
    p["mobile"] = g.user["mobile"] or ""
    return render_template("profile.html", p=p, opts=_opts())


def _opts():
    return dict(genders=GENDERS, categories=CATEGORIES, courses=COURSES, states=STATES, years=YEARS)


@app.route("/scholarships")
@login_required("student")
def scholarships():
    profile = get_profile(g.user["id"])
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "all")
    sql, args = "SELECT * FROM scholarships WHERE 1=1", []
    if q:
        sql += " AND (title LIKE ? OR provider LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY is_active DESC, deadline='', deadline"
    applied = {r["scholarship_id"]: r["status"] for r in
               query("SELECT scholarship_id, status FROM applications WHERE student_id=?", (g.user["id"],))}
    eligible, not_eligible = [], []
    for s in query(sql, args):
        res = check_eligibility(profile, s)
        it = dict(s=s, res=res, applied=applied.get(s["id"]),
                  closed=(not s["is_active"]) or deadline_passed(s))
        (eligible if res["eligible"] else not_eligible).append(it)
    if show == "eligible":
        not_eligible = []
    return render_template("scholarships.html", eligible=eligible, not_eligible=not_eligible,
                           profile=profile, q=q, show=show)


@app.route("/report")
@login_required("student")
def eligibility_report():
    profile = get_profile(g.user["id"])
    if not profile:
        flash("Complete your profile to get the eligibility report.", "warn")
        return redirect(url_for("profile"))
    eligible, not_eligible = [], []
    for s in query("SELECT * FROM scholarships ORDER BY is_active DESC, title"):
        res = check_eligibility(profile, s)
        (eligible if res["eligible"] else not_eligible).append(
            dict(s=s, failed=[c for c in res["checks"] if not c["ok"]], notes=res.get("notes", [])))
    return render_template("report.html", profile=profile, eligible=eligible,
                           not_eligible=not_eligible, today=date.today().strftime("%d %b %Y"))


@app.route("/scholarships/<int:sid>")
@login_required("student")
def scholarship_detail(sid):
    s = query("SELECT * FROM scholarships WHERE id=?", (sid,), one=True) or abort(404)
    profile = get_profile(g.user["id"])
    existing = query("SELECT * FROM applications WHERE student_id=? AND scholarship_id=?",
                     (g.user["id"], sid), one=True)
    return render_template("scholarship_detail.html", s=s, res=check_eligibility(profile, s),
                           existing=existing, docs=apply_fields(s),
                           closed=(not s["is_active"]) or deadline_passed(s))


def _save_upload(file):
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXT:
        return None, f"'{name}': only PDF, JPG or PNG files are allowed."
    data = file.read()
    if not data:
        return None, f"'{name}' is empty."
    if len(data) > MAX_FILE_BYTES:
        return None, f"'{name}' is larger than 2 MB."
    stored = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(UPLOAD_DIR, stored), "wb") as out:
        out.write(data)
    return (stored, name), None


ID_DOCS = [("Aadhaar Card", True), ("PAN Card", False)]  # (label, required). Every application asks for these.
_ID_WORDS = re.compile(r"aadhaar|aadhar|pan card|^id proof$|identity", re.I)


def apply_fields(s):
    """Upload fields for an application: Aadhaar (required), PAN (optional), then the scheme's own documents.
    Scheme documents that are just an ID proof are dropped because Aadhaar/PAN already cover them."""
    own = [(d, True) for d in split_list(s["required_docs"]) if not _ID_WORDS.search(d)]
    return ID_DOCS + own


@app.route("/scholarships/<int:sid>/apply", methods=["GET", "POST"])
@login_required("student")
def apply(sid):
    s = query("SELECT * FROM scholarships WHERE id=?", (sid,), one=True) or abort(404)
    profile = get_profile(g.user["id"])
    res = check_eligibility(profile, s)
    if not res["profile_complete"]:
        flash("Complete your profile before applying.", "warn")
        return redirect(url_for("profile"))
    if query("SELECT 1 FROM applications WHERE student_id=? AND scholarship_id=?",
             (g.user["id"], sid), one=True):
        flash("You have already applied for this scholarship.", "warn")
        return redirect(url_for("my_applications"))
    if not res["eligible"]:
        flash("You do not meet the eligibility criteria for this scholarship.", "error")
        return redirect(url_for("scholarship_detail", sid=sid))

    fields = apply_fields(s)
    if request.method == "POST":
        statement = request.form.get("statement", "").strip()
        errors, saved = [], []
        if len(statement) < 30:
            errors.append("Please write a short statement (at least 30 characters).")
        for i, (label, required) in enumerate(fields):
            f = request.files.get(f"doc_{i}")
            if not f or not f.filename:
                if required:
                    errors.append(f"Upload your {label}.")
                continue
            ok, err = _save_upload(f)
            if err:
                errors.append(err)
            else:
                saved.append((label,) + ok)
        if errors:
            for _, stored, _ in saved:
                os.remove(os.path.join(UPLOAD_DIR, stored))
            for e in errors:
                flash(e, "error")
            return render_template("apply.html", s=s, fields=fields, statement=statement), 400
        try:
            aid = execute("INSERT INTO applications (student_id, scholarship_id, statement) VALUES (?,?,?)",
                          (g.user["id"], sid, statement))
        except sqlite3.IntegrityError:
            flash("You have already applied for this scholarship.", "warn")
            return redirect(url_for("my_applications"))
        for label, stored, original in saved:
            execute("INSERT INTO documents (application_id,label,stored_name,original_name) VALUES (?,?,?,?)",
                    (aid, label, stored, original))
        flash("Application submitted successfully.", "ok")
        return redirect(url_for("application_detail", aid=aid))
    return render_template("apply.html", s=s, fields=fields, statement="")


@app.route("/applications")
@login_required("student")
def my_applications():
    rows = query("""SELECT a.*, s.title, s.provider, s.amount FROM applications a
                    JOIN scholarships s ON s.id=a.scholarship_id
                    WHERE a.student_id=? ORDER BY a.submitted_at DESC""", (g.user["id"],))
    return render_template("applications.html", rows=rows)


def _load_application(aid):
    a = query("""SELECT a.*, s.title, s.provider, s.amount, u.name AS student_name, u.email AS student_email,
                 u.mobile AS student_mobile
                 FROM applications a JOIN scholarships s ON s.id=a.scholarship_id
                 JOIN users u ON u.id=a.student_id WHERE a.id=?""", (aid,), one=True) or abort(404)
    if g.user["role"] != "admin" and a["student_id"] != g.user["id"]:
        abort(403)
    return a


@app.route("/applications/<int:aid>")
@login_required()
def application_detail(aid):
    a = _load_application(aid)
    docs = query("SELECT * FROM documents WHERE application_id=?", (aid,))
    return render_template("application_detail.html", a=a, docs=docs)


@app.route("/documents/<int:did>")
@login_required()
def download_document(did):
    d = query("""SELECT d.*, a.student_id FROM documents d JOIN applications a ON a.id=d.application_id
                 WHERE d.id=?""", (did,), one=True) or abort(404)
    if g.user["role"] != "admin" and d["student_id"] != g.user["id"]:
        abort(403)
    return send_from_directory(UPLOAD_DIR, d["stored_name"], download_name=d["original_name"])


@app.route("/applications/<int:aid>/withdraw", methods=["POST"])
@login_required("student")
def withdraw(aid):
    a = _load_application(aid)
    if a["status"] not in ("Submitted", "Under Review"):
        flash("Only pending applications can be withdrawn.", "error")
        return redirect(url_for("application_detail", aid=aid))
    for d in query("SELECT stored_name FROM documents WHERE application_id=?", (aid,)):
        try:
            os.remove(os.path.join(UPLOAD_DIR, d["stored_name"]))
        except OSError:
            pass
    execute("DELETE FROM applications WHERE id=?", (aid,))
    flash("Application withdrawn.", "ok")
    return redirect(url_for("my_applications"))


# ------------------------------------------------------------------- admin
@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    one = lambda sql: query(sql, one=True)[0]
    stats = dict(
        students=one("SELECT COUNT(*) FROM users WHERE role='student'"),
        scholarships=one("SELECT COUNT(*) FROM scholarships WHERE is_active=1"),
        applications=one("SELECT COUNT(*) FROM applications"),
        disbursed=one("""SELECT COALESCE(SUM(s.amount),0) FROM applications a
                         JOIN scholarships s ON s.id=a.scholarship_id WHERE a.status='Approved'"""),
    )
    by_status = {r["status"]: r["c"] for r in
                 query("SELECT status, COUNT(*) c FROM applications GROUP BY status")}
    by_status = {st: by_status.get(st, 0) for st in STATUSES}
    recent = query("""SELECT a.id, a.status, a.submitted_at, s.title, u.name FROM applications a
                      JOIN scholarships s ON s.id=a.scholarship_id JOIN users u ON u.id=a.student_id
                      ORDER BY a.submitted_at DESC LIMIT 8""")
    top = query("""SELECT s.title, COUNT(a.id) c FROM scholarships s
                   LEFT JOIN applications a ON a.scholarship_id=s.id
                   GROUP BY s.id ORDER BY c DESC LIMIT 5""")
    return render_template("admin_dashboard.html", stats=stats, by_status=by_status,
                           recent=recent, top=top)


@app.route("/admin/scholarships")
@login_required("admin")
def admin_scholarships():
    rows = query("""SELECT s.*, (SELECT COUNT(*) FROM applications a WHERE a.scholarship_id=s.id) AS apps
                    FROM scholarships s ORDER BY s.is_active DESC, s.deadline='', s.deadline""")
    return render_template("admin_scholarships.html", rows=rows, today=date.today().isoformat())


def _scholarship_from_form(f):
    errors = []
    title, provider = f.get("title", "").strip(), f.get("provider", "").strip()
    if not title: errors.append("Title is required.")
    if not provider: errors.append("Provider is required.")

    def opt_num(key, label, cast=float):
        raw = f.get(key, "").strip()
        if raw == "":
            return None
        try:
            v = cast(raw)
        except ValueError:
            errors.append(f"{label} must be a number.")
            return None
        if v < 0:
            errors.append(f"{label} cannot be negative.")
        return v

    amount = opt_num("amount", "Amount") or 0
    deadline = f.get("deadline", "").strip()  # blank = dates are set by a state portal
    if deadline:
        try:
            date.fromisoformat(deadline)
        except ValueError:
            errors.append("Enter a valid deadline date.")
    start = f.get("start_date", "").strip()
    if start:
        try:
            date.fromisoformat(start)
            if deadline and date.fromisoformat(start) > date.fromisoformat(deadline):
                errors.append("Start date must be before the deadline.")
        except ValueError:
            errors.append("Enter a valid start date.")
    url = f.get("official_url", "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        errors.append("Official website must start with http:// or https://")
    data = dict(
        scheme_category=f.get("scheme_category", "").strip(), official_url=url,
        start_date=start or None,
        eligible_years=",".join(f.getlist("eligible_years")),
        min_disability_percent=opt_num("min_disability_percent", "Minimum disability %"),
        title=title, provider=provider, description=f.get("description", "").strip(),
        amount=amount, deadline=deadline, other_conditions=f.get("other_conditions", "").strip(),
        min_percentage=opt_num("min_percentage", "Minimum percentage"),
        max_income=opt_num("max_income", "Maximum income"),
        max_age=opt_num("max_age", "Maximum age", int),
        categories=",".join(f.getlist("categories")), genders=",".join(f.getlist("genders")),
        courses=",".join(f.getlist("courses")), states=",".join(f.getlist("states")),
        disability_only=1 if f.get("disability_only") else 0,
        required_docs=",".join(split_list(f.get("required_docs", ""))),
        is_active=1 if f.get("is_active") else 0,
    )
    return data, errors


@app.route("/admin/scholarships/new", methods=["GET", "POST"])
@app.route("/admin/scholarships/<int:sid>/edit", methods=["GET", "POST"])
@login_required("admin")
def admin_scholarship_form(sid=None):
    s = query("SELECT * FROM scholarships WHERE id=?", (sid,), one=True) if sid else None
    if sid and not s:
        abort(404)
    if request.method == "POST":
        data, errors = _scholarship_from_form(request.form)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("admin_scholarship_form.html", s=data, sid=sid, opts=_opts()), 400
        if sid:
            sets = ",".join(f"{k}=?" for k in data)
            execute(f"UPDATE scholarships SET {sets} WHERE id=?", list(data.values()) + [sid])
            flash("Scholarship updated.", "ok")
        else:
            cols, marks = ",".join(data), ",".join("?" for _ in data)
            execute(f"INSERT INTO scholarships ({cols}) VALUES ({marks})", list(data.values()))
            flash("Scholarship created.", "ok")
        return redirect(url_for("admin_scholarships"))
    return render_template("admin_scholarship_form.html",
                           s=dict(s) if s else dict(
                               title="", provider="", description="", scheme_category="", official_url="",
                               amount=None, start_date="", deadline="", min_percentage=None,
                               max_income=None, max_age=None, categories="", genders="", courses="",
                               eligible_years="", states="", disability_only=0,
                               min_disability_percent=None, required_docs="", other_conditions="", is_active=1),
                           sid=sid, opts=_opts())


@app.route("/admin/scholarships/<int:sid>/toggle", methods=["POST"])
@login_required("admin")
def admin_toggle_scholarship(sid):
    execute("UPDATE scholarships SET is_active = 1 - is_active WHERE id=?", (sid,))
    flash("Scholarship status changed.", "ok")
    return redirect(url_for("admin_scholarships"))


@app.route("/admin/applications")
@login_required("admin")
def admin_applications():
    status, sid, q = request.args.get("status", ""), request.args.get("scholarship", ""), request.args.get("q", "").strip()
    sql = """SELECT a.id, a.status, a.submitted_at, s.title, u.name, u.email FROM applications a
             JOIN scholarships s ON s.id=a.scholarship_id JOIN users u ON u.id=a.student_id WHERE 1=1"""
    args = []
    if status in STATUSES:
        sql += " AND a.status=?"; args.append(status)
    if sid.isdigit():
        sql += " AND a.scholarship_id=?"; args.append(int(sid))
    if q:
        sql += " AND (u.name LIKE ? OR u.email LIKE ? OR u.mobile LIKE ?)"; args += [f"%{q}%", f"%{q}%", f"%{q}%"]
    sql += " ORDER BY a.submitted_at DESC"
    return render_template("admin_applications.html", rows=query(sql, args), statuses=STATUSES,
                           schs=query("SELECT id,title FROM scholarships ORDER BY title"),
                           f=dict(status=status, scholarship=sid, q=q))


@app.route("/admin/applications/<int:aid>/review", methods=["POST"])
@login_required("admin")
def admin_review(aid):
    a = _load_application(aid)
    status = request.form.get("status")
    remarks = request.form.get("remarks", "").strip()
    if status not in STATUSES[1:]:
        abort(400, "Invalid status.")
    if status == "Rejected" and not remarks:
        flash("Please add remarks explaining the rejection.", "error")
        return redirect(url_for("application_detail", aid=aid))
    execute("UPDATE applications SET status=?, admin_remarks=?, reviewed_at=CURRENT_TIMESTAMP WHERE id=?",
            (status, remarks, aid))
    if status != a["status"]:
        mail_status_change(a, status, remarks)
    flash(f"Application marked {status}.", "ok")
    return redirect(url_for("application_detail", aid=aid))


# ------------------------------------------------------------ template misc
@app.template_filter("inr")
def inr(v):
    return "₹{:,.0f}".format(v or 0)


@app.template_filter("amt")
def amt(v):
    """Rupee amount, or 'Varies' when the scheme has no fixed amount."""
    return inr(v) if v else "Varies"


@app.template_filter("days_to")
def days_to(v):
    try:
        return (date.fromisoformat(v) - date.today()).days
    except (TypeError, ValueError):
        return None


@app.template_filter("closing")
def closing(v):
    d = days_to(v)
    if d is None:
        return ""
    if d < 0:
        return "Closed"
    if d == 0:
        return "Closes today"
    if d == 1:
        return "Closes tomorrow"
    return f"Closes in {d} days"


@app.template_filter("dt")
def dt(v):
    try:
        return datetime.fromisoformat(v).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return v or "—"


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, msg="You don't have access to this page."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, msg="Page not found."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, msg=getattr(e, "description", "Bad request.")), 400


@app.errorhandler(413)
def too_large(_e):
    return render_template("error.html", code=413, msg="Upload too large (max 2 MB per file)."), 413


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", 5000)))