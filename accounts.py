import os
import re
import sqlite3
from contextlib import closing, contextmanager
from recovery import fingerprint, install_recovery
from starlette.concurrency import run_in_threadpool
from urllib.parse import urlsplit

from fastapi import Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash


class BodyLimit:
    def __init__(self, app, limit):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        remaining = self.limit

        async def limited_receive():
            nonlocal remaining
            message = await receive()
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "Request too large.")
            return message

        await self.app(scope, limited_receive, send)


def install_accounts(app, sessions, lock, templates, instance, max_bytes):
    app.add_middleware(BodyLimit, limit=max_bytes)
    app.state.accounts = instance / "accounts.sqlite3"

    @contextmanager
    def database():
        os.makedirs(instance, mode=0o700, exist_ok=True)
        with closing(sqlite3.connect(app.state.accounts)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS accounts (email TEXT PRIMARY KEY, digest TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS resets (token_hash TEXT PRIMARY KEY, email TEXT, created INTEGER, client TEXT)')
            yield db

    def session_valid(identity, version):
        with database() as db:
            row = db.execute('SELECT digest FROM accounts WHERE email=?', (identity,)).fetchone()
            return bool(row and version == fingerprint(row[0]))

    def switch_user(request, identity=None):
        session = request.session
        with lock:
            sessions.pop(session.get('id'), None)
        session.clear()
        if identity:
            session['identity'] = identity

    install_recovery(app, templates, database, switch_user)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if (origin and urlsplit(origin).netloc != request.headers.get("host")) or request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"error": "Open the app and try again."}, 403)
        identity = request.session.get("identity")
        if identity and identity != "guest" and not request.url.path.startswith("/static/"):
            if not await run_in_threadpool(session_valid, identity, request.session.get("version")):
                switch_user(request)
        if request.url.path.startswith("/api/") and not request.session.get("identity"):
            return JSONResponse({"error": "Session expired. Return home to sign in or continue as a guest."}, 401)
        response = await call_next(request)
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/guest")
    def guest(request: Request):
        switch_user(request, "guest")
        return RedirectResponse("/interview", 303)

    @app.post("/logout")
    def logout(request: Request):
        switch_user(request)
        return RedirectResponse("/", 303)

    @app.get("/login", include_in_schema=False)
    @app.get("/register", include_in_schema=False)
    def account_form(request: Request):
        return templates.TemplateResponse(request, "account.html",
            {"register": request.url.path == "/register", "email": ""})

    @app.post("/login")
    @app.post("/register")
    def account(request: Request, email: str = Form(""), password: str = Form(""),
                confirm_password: str = Form("")):
        register = request.url.path == "/register"
        email = email.strip().lower()

        def page(error):
            return templates.TemplateResponse(request, "account.html",
                {"register": register, "email": email, "error": error}, status_code=400)

        if len(email) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            return page('Enter a valid email address.')
        if not 7 <= len(password) <= 256:
            return page('Use a password between 7 and 256 characters.')
        if register and password != confirm_password:
            return page('Passwords do not match.')
        with database() as db:
            if register:
                try:
                    digest = generate_password_hash(password)
                    db.execute('INSERT INTO accounts VALUES (?, ?)', (email, digest))
                except sqlite3.IntegrityError:
                    return page('This email is already registered. Try signing in.')
            else:
                row = db.execute('SELECT digest FROM accounts WHERE email = ?', (email,)).fetchone()
                if not row or not check_password_hash(row[0], password):
                    return page('Email or password is incorrect.')
                digest = row[0]
        switch_user(request, email)
        request.session["version"] = fingerprint(digest)
        return RedirectResponse("/interview", 303)
