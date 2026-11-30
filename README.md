# Smart Scholarship Eligibility and Application Management Portal

Flask + SQLite web app. Students enter their details once, the portal checks them against every
scholarship's rules (with a pass/fail reason for each rule), and eligible students can apply, upload
documents and track the result. Admins manage scholarships and review applications.

## Run

```bash
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000
```

The database (`portal.db`) and **20 real scholarships** (central, Tamil Nadu, private) are created automatically on first run.
See `SOURCES.md` for where each scheme's data came from and how confident it is.

**Already have a `portal.db`?** Run this once to add the 20 schemes and switch off the old demo ones:

```bash
py seed_real_schemes.py
```

**Default admin:** `admin@portal.com` / `Admin@123` — change this before any real use.
Students sign up themselves at `/register`.

## Features

**Student**
- Register / log in, profile (age, gender, community, income, marks, course, year, domicile, disability %)
- Scholarships page split into **Eligible** and **Not eligible** (with the exact reasons)
- Detail page: category, start/end dates, open/closed, rule-by-rule checklist, required documents,
  link to the **official website**
- Apply with statement + required document uploads (PDF/JPG/PNG, max 2 MB each)
- Track status (Submitted → Under Review → Approved / Rejected) with reviewer remarks; withdraw pending applications

**Admin**
- Dashboard: totals, applications by status, most-applied scholarships, recent applications
- Create / edit / enable / disable scholarships with all rule fields
- Filter applications by status, scholarship, student; view documents; approve / reject (remarks required for reject)

## Mobile number and ID proof

- Sign up asks for a 10-digit Indian mobile number (`+91` and `0` prefixes are accepted). The number can be edited in **My profile**.
- Log in with **email or mobile number** plus password. SMS OTP login is not included: it needs an SMS gateway such as MSG91 or Twilio.
- Every application asks for an **Aadhaar card** (required) and a **PAN card** (optional) upload, plus the scholarship's own documents.
  Files are stored with random names and can be opened only by the student and admins. Admins also see the applicant's mobile number and can search by it.
- Older databases are upgraded automatically (the `mobile` column is added on start). Existing students can log in with email and add a number in My profile.

## Scholarship fields (stored per scholarship)

| Field | Meaning |
|---|---|
| title, provider, description, amount | basic info. Amount 0 shows as 'Varies' |
| scheme_category | Merit, Girl student, SC/ST, Disability… |
| min_percentage | minimum marks |
| max_income | annual family income limit |
| courses | eligible course levels (School/Diploma/UG/PG/PhD) |
| eligible_years | e.g. 1st Year, 2nd Year (Lateral Entry) |
| categories | community: General, OBC, BC, MBC, SC, ST, EWS |
| genders, max_age | optional restrictions |
| states | domicile requirement |
| disability_only, min_disability_percent | e.g. 40% or above |
| other_conditions | conditions the portal cannot check, e.g. 'first graduate in family; government school' (separate with `;`) |
| required_docs | documents the student must upload |
| start_date, deadline | application window. Leave the deadline blank when a state portal sets the dates |
| is_active | open / closed switch |
| official_url | official application website |

Empty / blank = no restriction for that rule.

## Eligibility engine

`eligibility.py` → `check_eligibility(profile, scholarship)` returns
`{eligible, profile_complete, checks: [{label, ok, detail}]}`. A student is eligible only if every
check passes. To add a rule, add a column in `schema.sql`, a field in the admin form, and one
`add(...)` call in `check_eligibility`.

## Project layout

```
app.py            routes, auth, uploads, admin
eligibility.py    rule engine
schema.sql        database schema
templates/        Jinja pages
static/style.css  styling
uploads/          uploaded documents (created at runtime)
```

## Security notes

- Passwords hashed (Werkzeug); CSRF token on every POST; parameterised SQL; role checks on every route
- Documents are served only to the owning student and admins; uploads renamed to random names
- Set `SECRET_KEY` in the environment for production, and run behind a real WSGI server (e.g. gunicorn)
- If you change `schema.sql` after `portal.db` exists, delete `portal.db` to recreate it (or write a migration)
