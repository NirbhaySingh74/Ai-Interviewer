# AI Interviewer

Practice a text or video interview based on your résumé and target role. Groq generates questions and evaluates your answers. The final scorecard includes feedback and a practice exercise.

The Streamlit frontend runs the FastAPI application in the same Python process. It uses a Streamlit component to display the existing Jinja2 templates, CSS and browser interactions. No separate backend deployment is needed. The standalone FastAPI entrypoint remains available.

## Run locally

Use Python 3.13 and uv. Keep your existing `.env` or copy `.env.example` to `.env` if you are starting fresh. Set `GROQ_API_KEY`. Video also needs `BEYOND_PRESENCE_API_KEY` and `BEYOND_PRESENCE_AVATAR_ID`. Check provider quotas and pricing before starting a call.

```sh
uv venv --python 3.13
uv pip install -r requirements.txt
.venv/bin/streamlit run streamlit_app.py
```

Open [AI Interviewer on Streamlit](http://localhost:8501). The Streamlit session keeps the signed FastAPI cookie on the server. Reloading the browser tab starts a new Streamlit session. Use the app’s navigation while interviewing.

To use the original standalone FastAPI version instead, run `.venv/bin/python app.py` and open [port 8001](http://127.0.0.1:8001/) or [Swagger](http://127.0.0.1:8001/docs).

## Take an interview

1. Choose **Try Demo** for guest access, **Create Your Account** to register or **Log in**. Registration requires matching passwords of 7 to 256 characters. SQLite stores email addresses and password hashes in `instance/accounts.sqlite3`.
2. Enter your name and role, then upload a PDF with selectable text. Guests can use the sample AI Engineer profile instead. Both paths call Groq.
3. Choose text or video. If your plan requires hosted video, open the provider link, end the call there and return to get your score. For embedded video, grant microphone access, enable sound if needed and click **Finish interview**. Retry if the transcript is still processing.
4. Save or print the scorecard before leaving. Use one interview tab per session. Reloading loses the chat view.

## API and data handling

- `POST /api/prepare` accepts multipart fields `name`, `role` and `resume`. Groq receives the role and up to 14,000 characters extracted from the first six pages. The default upload limit is 5 MB.
- `POST /api/sample` prepares questions using a synthetic profile.
- `POST /api/interview` accepts JSON actions `text`, `answer`, `video` and `finish`. An answer includes the zero-based question index and answer text. These endpoints require a guest or account session.
- Groq evaluates the answers or video transcript. Python averages the knowledge, evidence and clarity ratings. Scores are for practice. Transcription errors can affect them.
- Active interviews expire after one hour and are cleared on restart. Expired data is purged when new interviews are prepared. Providers may retain submitted data. Beyond Presence receives generated questions and microphone audio. The app attempts to delete the avatar agent after scoring. Abandoned calls can leave agents in the provider account.

## Deploy on Streamlit Community Cloud

1. Push the project to GitHub, including `streamlit_app.py`, `app.py`, `accounts.py`, `templates/`, `static/`, `requirements.txt` and `.streamlit/config.toml`. Keep `.env`, `.streamlit/secrets.toml` and `instance/` private.
2. In [Community Cloud](https://share.streamlit.io/), create an app, choose the repository and branch, and set **Main file path** to `streamlit_app.py`. Select Python **3.13** under **Advanced settings**.
3. Add the following as root-level [Streamlit secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management). Replace the placeholders with private values. Generate a unique session secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

```toml
GROQ_API_KEY = "your-groq-key"
GROQ_MODEL = "openai/gpt-oss-120b"
BEYOND_PRESENCE_API_KEY = "your-beyond-presence-key"
BEYOND_PRESENCE_AVATAR_ID = "your-avatar-id"
SESSION_SECRET = "your-random-secret"
MAX_RESUME_MB = "5"
INTERVIEW_QUESTION_BUDGET = "8"
```

4. Deploy and test **Try Demo** with the sample résumé. Verify microphone access and transcript scoring on the deployed origin. The hosted avatar opens in a separate tab. Keep the original app tab open.

**Cloud limitations.** Treat SQLite accounts as temporary on Community Cloud. Local accounts are excluded from Git, and server storage can reset. Use a managed database before promising durable accounts. Running interviews use process memory and end on server restart. The Streamlit entrypoint calls the API internally and does not publish Swagger routes. Guest activity uses your provider quotas. Apply spending and usage limits before sharing widely.

## Alternative deployment with standalone FastAPI

For a [Render FastAPI web service](https://render.com/docs/deploy-fastapi), use Python 3.13 and these commands from the repository root.

**Build**

```sh
pip install -r requirements.txt
```

**Start**

```sh
uvicorn app:app --host 0.0.0.0 --port "$PORT" --workers 1
```

- Set provider credentials and a long random `SESSION_SECRET` in the host's environment settings. Never commit `.env` or `instance/`. The Uvicorn command uses the host's port directly.
- Keep one process and one replica while interviews are stored in memory. Restarts end active interviews even with a stable signing secret.
- Mount persistent storage at the project's `instance/` directory for SQLite or migrate accounts to a managed database. [Render free web services](https://render.com/docs/free) lose local files on restart, redeploy or spin-down. Local accounts do not transfer automatically.
- Before public access, configure HTTPS and secure cookies, restrict login and guest API usage, isolate PDF processing and schedule provider cleanup. Set spending limits and test microphone access, hosted video and transcript retrieval on the deployed origin.

## Tests

```sh
.venv/bin/python -m unittest -v
node test_chat.cjs
```

The Python suite uses synthetic PDFs and simulated AI providers. The JavaScript checks use Node.js. To test a live avatar as a guest, use **Try Demo**.
