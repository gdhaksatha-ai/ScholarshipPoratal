"""One-time passwords sent to a mobile number (sign-up check and OTP login).

Codes are stored hashed, expire after 5 minutes, allow 5 wrong tries, and can be re-sent at most once
every 30 seconds and 5 times an hour per number.

SMS provider is chosen with the OTP_PROVIDER environment variable:
  console (default)  no SMS is sent. The code is printed in the server log and shown on the page.
                     Good for a demo or a college project. Do not use it for real users.
  brevo              FREE email OTP over HTTPS (works on Render free). Needs BREVO_API_KEY, MAIL_FROM
                     (a sender address verified in Brevo). Free plan: about 300 emails a day.
  smtp               email OTP over SMTP: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM.
                     Render free web services block SMTP ports, so use brevo there.
  twilio             needs TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM
  msg91              needs MSG91_AUTHKEY, MSG91_TEMPLATE_ID (an approved DLT OTP template)
The brevo, smtp, twilio and msg91 calls follow each provider's public API but have not been run against a live account.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import smtplib
from email.message import EmailMessage
import time
import urllib.parse
import urllib.request

TTL_SECONDS = 300
MAX_TRIES = 5
RESEND_AFTER = 30
MAX_PER_HOUR = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS otps (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    mobile     TEXT NOT NULL,
    purpose    TEXT NOT NULL,
    code_hash  TEXT NOT NULL,
    expires_at REAL NOT NULL,
    tries      INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_otps_mobile ON otps(mobile, purpose);
"""


def provider():
    return os.environ.get("OTP_PROVIDER", "console").strip().lower()


def is_demo():
    return provider() == "console"


def sends_email():
    return provider() in ("brevo", "smtp")


def mask_email(addr):
    name, _, host = addr.partition("@")
    return f"{name[:2]}{'*' * max(len(name) - 2, 2)}@{host}"


def _hash(code, mobile, purpose, key):
    return hmac.new(key.encode(), f"{mobile}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


def _post(url, data, headers):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def send_code(mobile, code, email=None):
    """Send the code by SMS or email. Returns None on success or an error message."""
    p = provider()
    if p == "console":
        print(f"[OTP demo] {mobile} / {email}: {code}", flush=True)
        return None
    try:
        if p in ("brevo", "smtp"):
            sender = os.environ.get("MAIL_FROM", "")
            if not (email and sender):
                return "Email is not configured."
            subject = "Your Scholarship Portal OTP"
            text = f"Your OTP is {code}. It is valid for 5 minutes. Do not share it with anyone."
            if p == "brevo":
                key = os.environ.get("BREVO_API_KEY", "")
                if not key:
                    return "Email is not configured."
                payload = {"sender": {"name": "Scholarship Portal", "email": sender},
                           "to": [{"email": email}], "subject": subject, "textContent": text}
                _post("https://api.brevo.com/v3/smtp/email", json.dumps(payload).encode(),
                      {"api-key": key, "Content-Type": "application/json", "Accept": "application/json"})
            else:
                msg = EmailMessage()
                msg["From"], msg["To"], msg["Subject"] = sender, email, subject
                msg.set_content(text)
                host, port = os.environ.get("SMTP_HOST", ""), int(os.environ.get("SMTP_PORT", "587"))
                if not host:
                    return "Email is not configured."
                with smtplib.SMTP(host, port, timeout=10) as smtp:
                    smtp.starttls()
                    smtp.login(os.environ.get("SMTP_USER", ""), os.environ.get("SMTP_PASSWORD", ""))
                    smtp.send_message(msg)
        elif p == "twilio":
            sid, token, sender = (os.environ.get(k, "") for k in ("TWILIO_SID", "TWILIO_TOKEN", "TWILIO_FROM"))
            if not (sid and token and sender):
                return "SMS is not configured."
            auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
            body = urllib.parse.urlencode({"To": f"+91{mobile}", "From": sender,
                                           "Body": f"{code} is your Scholarship Portal OTP. Valid for 5 minutes."}).encode()
            _post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", body,
                  {"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"})
        elif p == "msg91":
            key, tpl = os.environ.get("MSG91_AUTHKEY", ""), os.environ.get("MSG91_TEMPLATE_ID", "")
            if not (key and tpl):
                return "SMS is not configured."
            qs = urllib.parse.urlencode({"template_id": tpl, "mobile": f"91{mobile}", "authkey": key, "otp": code})
            _post(f"https://control.msg91.com/api/v5/otp?{qs}", json.dumps({}).encode(),
                  {"Content-Type": "application/json"})
        else:
            return "Unknown OTP_PROVIDER."
    except Exception as exc:  # network or provider error: do not leak details to the user
        print(f"[OTP] send failed: {exc}", flush=True)
        return "Could not send the OTP. Try again in a minute."
    return None


def issue(db, mobile, purpose, key, email=None):
    """Create and send a code. Returns (ok, message, code_if_demo)."""
    now = time.time()
    last = db.execute("SELECT created_at FROM otps WHERE mobile=? AND purpose=? ORDER BY id DESC LIMIT 1",
                      (mobile, purpose)).fetchone()
    if last and now - last[0] < RESEND_AFTER:
        wait = int(RESEND_AFTER - (now - last[0])) + 1
        return False, f"Please wait {wait} seconds before asking for another OTP.", None
    sent = db.execute("SELECT COUNT(*) FROM otps WHERE mobile=? AND created_at>?", (mobile, now - 3600)).fetchone()[0]
    if sent >= MAX_PER_HOUR:
        return False, "Too many OTP requests for this number. Try again in an hour.", None
    code = f"{secrets.randbelow(10**6):06d}"
    err = send_code(mobile, code, email)
    if err:
        return False, err, None
    db.execute("UPDATE otps SET expires_at=0 WHERE mobile=? AND purpose=?", (mobile, purpose))  # older codes stop working
    db.execute("DELETE FROM otps WHERE created_at<?", (now - 7200,))
    db.execute("INSERT INTO otps (mobile, purpose, code_hash, expires_at, created_at) VALUES (?,?,?,?,?)",
               (mobile, purpose, _hash(code, mobile, purpose, key), now + TTL_SECONDS, now))
    db.commit()
    return True, "OTP sent.", (code if is_demo() else None)


def verify(db, mobile, purpose, code, key):
    """Check a code. Returns (ok, message). A code works once."""
    row = db.execute("SELECT id, code_hash, expires_at, tries FROM otps WHERE mobile=? AND purpose=? ORDER BY id DESC LIMIT 1",
                     (mobile, purpose)).fetchone()
    if not row:
        return False, "No OTP was requested for this number. Ask for a new one."
    if time.time() > row[2]:
        return False, "This OTP has expired. Ask for a new one."
    if row[3] >= MAX_TRIES:
        db.execute("UPDATE otps SET expires_at=0 WHERE id=?", (row[0],))
        db.commit()
        return False, "Too many wrong tries. Ask for a new OTP."
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if not hmac.compare_digest(row[1], _hash(code, mobile, purpose, key)):
        db.execute("UPDATE otps SET tries=tries+1 WHERE id=?", (row[0],))
        db.commit()
        left = MAX_TRIES - row[3] - 1
        return False, f"Wrong OTP. {left} {'try' if left == 1 else 'tries'} left."
    db.execute("UPDATE otps SET expires_at=0 WHERE id=?", (row[0],))
    db.commit()
    return True, "Verified."
