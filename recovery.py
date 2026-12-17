import hashlib
import logging
import os
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.parse import urlsplit

from fastapi import BackgroundTasks, Form, Request
from werkzeug.security import generate_password_hash


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def mail_ready():
    url = urlsplit(os.getenv("APP_HOST", "http://127.0.0.1:8001"))
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM") and url.hostname and
                (url.scheme == "https" or (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"))))


def send_reset(email, token):
    base = os.getenv("APP_HOST", "http://127.0.0.1:8001").rstrip("/")
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "Reset your AI Interviewer password"
    message.set_content(
        "Use this link to choose a new password within 15 minutes. It works once.\n\n"
        f"{base}/reset-password#{token}\n\n"
        "If you didn’t request this change, you can ignore this email."
    )
    port = int(os.getenv("SMTP_PORT", "587"))
    context = ssl.create_default_context()
    host = os.environ["SMTP_HOST"]
    client = smtplib.SMTP_SSL(host, port, timeout=15, context=context) if port == 465 else smtplib.SMTP(host, port, timeout=15)
    with client as smtp:
        if port != 465:
            smtp.starttls(context=context)
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message, to_addrs=[email])


def install_recovery(app, templates, database, switch_user):
    def page(request, mode, error=None, status=200):
        return templates.TemplateResponse(request, "recovery.html", {"mode": mode, "error": error},
                                          status_code=status, headers={"Referrer-Policy": "no-referrer"})

    @app.get("/forgot-password", include_in_schema=False)
    def forgot(request: Request):
        return page(request, "forgot")

    def issue(email, client):
        now = int(time.time())
        token = secrets.token_urlsafe(32)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM resets WHERE created <= ?", (now-900,))
            if not db.execute("SELECT 1 FROM accounts WHERE email=?", (email,)).fetchone():
                return
            if db.execute("SELECT COUNT(*) FROM resets WHERE client=?", (client,)).fetchone()[0] >= 10:
                return
            if db.execute("SELECT 1 FROM resets WHERE email=? AND created>?", (email, now-60)).fetchone():
                return
            db.execute("INSERT INTO resets VALUES (?, ?, ?, ?)", (fingerprint(token), email, now, client))
        try:
            send_reset(email, token)
        except (OSError, ValueError, KeyError):
            logging.getLogger(__name__).error("Password reset delivery failed. Check SMTP settings.")
            with database() as db:
                db.execute("DELETE FROM resets WHERE token_hash=?", (fingerprint(token),))

    @app.post("/forgot-password")
    def request_reset(request: Request, tasks: BackgroundTasks, email: str = Form("")):
        if not mail_ready():
            return page(request, "forgot", "Reset emails are unavailable. The app owner needs to configure email delivery.", 503)
        email = email.strip().lower()
        if len(email) <= 254 and re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", email):
            tasks.add_task(issue, email, fingerprint(request.client.host if request.client else "local"))
        return page(request, "sent")

    @app.get("/reset-password", include_in_schema=False)
    def reset_form(request: Request):
        return page(request, "reset")

    @app.post("/reset-password")
    def reset(request: Request, token: str = Form(""), password: str = Form(""), confirm_password: str = Form("")):
        if not 7 <= len(password) <= 256 or password != confirm_password:
            return page(request, "reset", "Enter the same password in both fields, using 7 to 256 characters.", 400)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT email FROM resets WHERE token_hash=? AND created>?",
                             (fingerprint(token), int(time.time())-900)).fetchone()
            if not row:
                return page(request, "invalid", status=400)
            db.execute("UPDATE accounts SET digest=? WHERE email=?", (generate_password_hash(password), row[0]))
            db.execute("DELETE FROM resets WHERE email=?", (row[0],))
        switch_user(request)
        return page(request, "done")
