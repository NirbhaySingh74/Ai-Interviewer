# Cadence · AI interview practice

A Python FastAPI app served by Uvicorn for résumé-based practice interviews. Groq plans questions and evaluates candidate responses. Text mode follows the generated plan. In video mode a Beyond Presence agent conducts the conversation over LiveKit using microphone input. The browser loads LiveKit from jsDelivr on demand.

## Run locally

Use Python 3.13 and uv. Keep your existing .env or copy .env.example to .env and fill in your credentials. Only video needs Beyond Presence. Check provider quotas and pricing before starting a call.

```sh
uv venv --python 3.13
uv pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python app.py
```

Open http://127.0.0.1:8001. Interactive API documentation is at http://127.0.0.1:8001/docs. Use a single Uvicorn worker because active interviews live in process memory. Use one tab per browser session. For video, grant microphone access, use Enable sound if needed and click Finish interview after the final answer. Retry scoring if the transcript is still processing.

If your plan requires hosted video, open the provider link in the interview page, end the call there and return to get your score.

## API and data flow

- POST /api/prepare accepts multipart name, role and resume. pypdf extracts up to six pages and 14,000 characters. Groq receives the role and extracted text. The response contains focus and count.
- POST /api/interview uses the same session cookie and a JSON action. Send text to get the current question, then answer with the zero-based index and answer string. Video uses video to obtain room credentials and finish to retrieve the transcript.
- Groq evaluates the transcript. Python validates three integer ratings and averages them with equal weights. Scores are subjective practice feedback. Speech recognition errors may affect video scores.
- Local sessions expire after one hour and are purged on subsequent preparations or server restart. Reloading loses the browser view. Interview answers are held in memory. Account records use SQLite. Remote providers may retain data. A video agent receives generated questions and the service handles audio. The app attempts agent deletion after scoring. Abandoned calls or failed cleanup can leave agents in your Beyond Presence account.
- Local development only. Add rate limits, isolated PDF processing, scheduled cleanup and shared session storage before hosting publicly.

Tests use synthetic PDFs and simulated providers. For a manual video check, confirm avatar playback, speak a distinct answer and verify the scorecard references it.

## Accounts and guest access

Start at / and choose Try Demo, Create Your Account or Log in. Guest access opens /interview immediately. Choose the sample AI Engineer profile to skip entering personal details. This still calls Groq and video may incur provider charges. Both modes use temporary interviews. Print your results before leaving.

Email and password accounts persist in instance/accounts.sqlite3. Passwords use Werkzeug password hashing. Sessions expire after one hour. A restart signs users out unless SESSION_SECRET is configured. This local prototype does not verify email ownership or provide password recovery. Before public hosting, configure HTTPS, secure cookies, login throttling and usage limits for guest API calls.

## Password reset emails

Set the following keys in your existing .env and restart the app. Use a sender authorized by your email provider. Keep credentials out of source control.

```ini
APP_HOST=http://127.0.0.1:8001
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_FROM=sender@example.com
SMTP_USER=sender@example.com
SMTP_PASSWORD=your-provider-app-password
```

Port 587 uses STARTTLS. Port 465 uses implicit TLS. APP_HOST is the trusted base URL for reset links. A localhost link only works on the machine running the app. For other devices, set a reachable HTTPS URL and run Uvicorn on the appropriate internal port.

Open Log in → Forgot password. Links expire after 15 minutes. Only a hash of the reset token is stored. A successful reset invalidates pending links and existing signed-in sessions. Mail is sent in a background task. Check server logs for SMTP errors if delivery fails.
