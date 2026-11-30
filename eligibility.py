"""Rule-based eligibility engine.

check_eligibility(profile, scholarship) returns:
    {"eligible": bool, "profile_complete": bool, "checks": [{"label", "ok", "detail"}]}

`profile` and `scholarship` can be sqlite3.Row objects or dicts.
"""
from datetime import date


def split_list(value):
    """'UG, PG ,' -> ['UG', 'PG']"""
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _get(row, key):
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def profile_is_complete(profile):
    if not profile:
        return False
    required = ["age", "gender", "category", "annual_income", "percentage", "course",
                "current_year", "state"]
    return all(_get(profile, k) not in (None, "") for k in required)


def split_notes(value):
    """'A; B' -> ['A', 'B']. Conditions the portal cannot verify itself."""
    return [v.strip() for v in (value or "").split(";") if v.strip()]


def deadline_passed(scholarship):
    try:
        return date.fromisoformat(scholarship["deadline"]) < date.today()
    except (ValueError, TypeError):
        return False


def check_eligibility(profile, scholarship):
    checks = []

    def add(label, ok, detail):
        checks.append({"label": label, "ok": bool(ok), "detail": detail})

    s = scholarship
    notes = split_notes(_get(s, "other_conditions"))

    complete = profile_is_complete(profile)
    if not complete:
        return {"eligible": False, "profile_complete": False, "checks": checks, "notes": notes}

    # Deadline / active
    if not _get(s, "is_active"):
        add("Scholarship open", False, "This scholarship is closed by the administrator.")
    elif not _get(s, "deadline"):
        add("Deadline", True, "No fixed deadline here. Dates are set by the official portal, so check the official website.")
    elif deadline_passed(s):
        add("Deadline", False, f"Applications closed on {s['deadline']}.")
    else:
        add("Deadline", True, f"Open until {s['deadline']}.")

    # Application start date
    start = _get(s, "start_date")
    if start:
        try:
            opened = date.fromisoformat(start) <= date.today()
        except ValueError:
            opened = True
        add("Application start", opened, f"Applications open from {start}.")

    # Percentage
    min_pct = _get(s, "min_percentage")
    if min_pct is not None:
        ok = profile["percentage"] >= min_pct
        add("Minimum marks", ok, f"Needs {min_pct:g}%, you have {profile['percentage']:g}%.")

    # Income
    max_inc = _get(s, "max_income")
    if max_inc is not None:
        ok = profile["annual_income"] <= max_inc
        add("Family income", ok,
            f"Limit is ₹{max_inc:,.0f}, your income is ₹{profile['annual_income']:,.0f}.")

    # Age
    max_age = _get(s, "max_age")
    if max_age is not None:
        ok = profile["age"] <= max_age
        add("Age limit", ok, f"Maximum age {max_age}, you are {profile['age']}.")

    # List based criteria
    for label, field, key in (
        ("Category", "categories", "category"),
        ("Gender", "genders", "gender"),
        ("Course level", "courses", "course"),
        ("Year of study", "eligible_years", "current_year"),
        ("Domicile state", "states", "state"),
    ):
        allowed = split_list(_get(s, field))
        if allowed:
            mine = (profile[key] or "").strip()
            ok = mine.lower() in [a.lower() for a in allowed]
            add(label, ok, f"Allowed: {', '.join(allowed)}. You: {mine or '—'}.")

    # Disability
    min_dis = _get(s, "min_disability_percent")
    if _get(s, "disability_only") or min_dis is not None:
        disabled = bool(profile["is_disabled"])
        mine = _get(profile, "disability_percent") or 0
        if min_dis is not None:
            ok = disabled and mine >= min_dis
            add("Disability", ok,
                f"Needs {min_dis:g}% or above. " + (f"You: {mine:g}%." if disabled else "You: not declared."))
        else:
            add("Disability", disabled, "Only for students with a disability.")

    return {
        "eligible": all(c["ok"] for c in checks),
        "profile_complete": True,
        "checks": checks,
        "notes": notes,
    }
