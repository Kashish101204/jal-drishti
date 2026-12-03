# Free public link: JAL-DRISHTI on Streamlit Community Cloud (P-30, F24)

The cloud app is the same dashboard as `streamlit run dashboard/app.py`. It reads the node's readings
straight from Firebase and runs the Telegram bot itself, so **the laptop does not need to be on**.
Cost: none (Streamlit Community Cloud, free tier; sign in with GitHub, no card).

## What is the same and what is different

| | Laptop version | Cloud link |
|---|---|---|
| Live readings from the node, verdicts, WQI, trends, compliance, analytics, alerts page | yes | yes |
| Telegram bot and automatic alerts (test mode: team group only) | yes | yes, while the app is awake |
| AI assistant (Gemini) | yes | yes, without the guideline lookup |
| Document search (IS 10500 / WHO / CPCB) | yes | no (too heavy for the free memory limit) |
| Forecasting | demo and real | stored forecasts on the SYNTHETIC demo; real data needs weeks |
| Needs the laptop | yes | no |

**Sleep:** with no visitors for about 12 hours the app sleeps. The next visitor sees "This app has
gone to sleep" and clicks **"Yes, get this app back up!"**; it takes 1-2 minutes, then re-reads every
reading from Firebase. While it sleeps, no Telegram alerts are sent. Alert history and subscribers
start again empty after a restart (readings never get lost: they are in Firebase).

**Only one bot at a time:** while the cloud app runs, do not run `python -m bot.main` on the laptop
(Telegram allows one copy). To keep the bot on the laptop instead, add `RUN_BOT = "0"` to the secrets.

## Setup (about 20 minutes, once)

1. Go to **https://share.streamlit.io** and choose **Continue with GitHub**. Allow Streamlit to see
   your repositories (including private ones).
2. Click **Create app**, then **Deploy a public app from GitHub** (or "from existing repo"):
   - Repository: your `jal-drishti` repository; Branch: `main`
   - **Main file path: `cloud/streamlit_app.py`**
   - App URL: pick a name, for example `jal-drishti-tiet` (the link becomes `https://<name>.streamlit.app`)
3. Open **Advanced settings**:
   - **Python version: 3.11**
   - **Secrets (easiest):** on the laptop run `python -m scripts.make_cloud_secrets`. It writes the
     whole block, correctly formatted, to `.streamlit/secrets.toml` (git-ignored) and prints only the
     names. Open that file, select all, copy, and paste it into the Secrets box.
   - **Secrets (by hand):** paste the block below and fill in your own values. Type them here only,
     never in a chat, a file in the repository or a screenshot.

   ```toml
   FIREBASE_DATABASE_URL = "the same value as in your .env"
   FIREBASE_PROJECT_ID = "the same value as in your .env"
   LLM_PROVIDER = "gemini"
   GEMINI_API_KEY = "the same value as in your .env"
   TELEGRAM_TOKEN = "the same value as in your .env"
   TELEGRAM_ADMIN_CHAT_IDS = "the same value as in your .env"
   TELEGRAM_TEST_GROUP_ID = "the same value as in your .env"
   FIREBASE_SERVICE_ACCOUNT_JSON = '''
   paste here the WHOLE content of your Firebase service-account .json file
   '''
   ```

   Use three **single** quotes `'''` around the JSON (not `"""`), so the key is pasted exactly.
4. Click **Deploy**. The first build takes about 5-10 minutes.
5. On the laptop, stop the bot (Ctrl+C in its window), because the cloud app now runs it.
6. Make the link open for everyone (the repository is private, so the app starts private): in the app,
   **Share** → **Make this app public** (or Settings → Sharing → "This app is public and searchable").
7. Check it in a private browser window (not signed in): Overview, Live Monitoring with **Live
   database**, Forecasting with **Synthetic demo**, and `/status` to the bot on Telegram.

## Later

- Every push to `main` on GitHub redeploys the app automatically.
- The app's logs: **Manage app** (bottom right of the app) → logs. Secrets never appear there.
- The synthetic demo inside the app comes from `cloud/demo.sqlite.gz`; rebuild it with
  `python -m cloud.package_demo` (about 3 minutes) and push.
- To stop the cloud app: share.streamlit.io → the app's menu → **Delete**. Nothing else changes.
