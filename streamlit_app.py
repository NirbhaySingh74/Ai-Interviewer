"""Single-service Streamlit frontend for AI Interviewer."""
import asyncio
import base64
import logging
import re

import httpx
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

st.set_page_config(page_title="AI Interviewer", page_icon="🎙️", layout="wide")
# Load Community Cloud's root-level secrets into the environment before app import.

try:
    st.secrets.get("GROQ_API_KEY")
except StreamlitSecretNotFoundError:
    pass

from app import MB, ROOT, app

PAGES = {"/", "/register", "/login", "/interview"}
FORMS = {"/guest", "/logout", "/register", "/login"}
API = {"/api/sample", "/api/prepare", "/api/interview"}


def render_document(html):
    """Bundle the same page assets without requiring a public static file server."""
    def style(match):
        css = (ROOT / "static" / match[1]).read_text()
        return f"<style>{css}</style>"

    html = re.sub(r'<link rel="stylesheet" href="/static/(home.css|style.css)[^"]*">', style, html)
    script = '<script defer src="/static/app.js"></script>'
    if script in html:
        source = (ROOT / "static/app.js").read_text()
        html = html.replace(script, "").replace("</body>", f"<script>{source}</script></body>")
    return html


async def dispatch(event, cookie):
    """Send only supported actions to the in-process API, never to an external URL."""
    path = event["path"]
    values = event.get("values", {})
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://interview.local",
                                 follow_redirects=True) as client:
        if cookie:
            client.cookies.set("session", cookie, domain="interview.local")
        if path in API:
            if path == "/api/prepare":
                encoded = event["pdf"]
                if len(encoded) > 4 * ((MB * 1048576 + 2) // 3):
                    raise ValueError(f"Choose a PDF up to {MB} MB.")
                pdf = base64.b64decode(encoded, validate=True)
                response = await client.post(path, data=values, files={"resume": ("resume.pdf", pdf, "application/pdf")})
            else:
                response = await client.post(path, json=values)
            output = {"result": response.json()}
        else:
            if event.get("submit") and path in FORMS:
                response = await client.post(path, data=values)
            elif path in PAGES:
                response = await client.get(path)
            else:
                raise ValueError("Unknown page.")
            output = {"page": response.url.path, "html": render_document(response.text)}
        return output, client.cookies.get("session")


def handle(event):
    state = st.session_state
    try:
        output, state.cookie = asyncio.run(dispatch(event, state.get("cookie")))
    except Exception as exc:
        logging.error("Interview action failed (%s)", type(exc).__name__)
        output = {"result": {"error": "Unable to complete this request. Please try again."}}
    if "html" in output:
        state.document = output
        state.page_id = event["id"]
    state.reply = {"id": event["id"], **output.get("result", {})}


def on_action():
    event = st.session_state.studio.action
    if event and event["id"] != st.session_state.reply["id"]:
        handle(event)


if "document" not in st.session_state:
    handle({"path": "/", "id": "home"})
if "document" not in st.session_state:
    st.error("Unable to load the interview app.")
    st.stop()

st.html("""<style>
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stStatusWidget"] {display:none}
[data-testid="stMainBlockContainer"] {padding:0;max-width:none}
[data-testid="stMainBlockContainer"] > div {gap:0}
</style>""")
studio = st.components.v2.component(
    "interview_studio",
    js=(ROOT / "static" / "streamlit.js").read_text(),
)
studio(key="studio", data={**st.session_state.document, "pageId": st.session_state.page_id,
                           "reply": st.session_state.reply, "limit": MB},
       on_action_change=on_action)
