# SmartSupport AI — ShopEase Support Platform

Authenticated Streamlit support application backed by SQLite and a LangGraph specialist workflow.

## Features

- Customer registration, sign-in, sign-out, and account-scoped conversation history.
- Customer conversation search, reopening, and response ratings/feedback.
- Support Agent human-escalation queue with assignment, notes, and resolution status.
- Admin dashboard with usage, response-time, feedback, and agent activity analytics.
- Admin user/role management, conversation and ticket search, audit trail, and security-event monitoring.
- Prompt-injection detection and login rate limiting.
- SQLite database auto-created at `database/smartsupport.db` (or `SMARTSUPPORT_DB_PATH`).
- Optional Gemini 2.5 Flash wording for the specialist workflow's verified answer. Without a key, the deterministic workflow still runs.

## Requirements

- Python 3.12 or 3.13
- Internet connection for installing packages and (optionally) calling Gemini

## Run in PyCharm (Windows PowerShell)

Open the extracted `Smart-Ai-System-main` folder — the folder containing this `main.py` — in PyCharm. In its terminal run:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q
python -m streamlit run main.py
```

Open the local URL printed by Streamlit (normally `http://localhost:8501`). Keep the terminal running.

## First launch

1. Create the first administrator account. The database enforces that only the first account can be created through the initial-admin flow.
2. Sign in as Admin. Open **Gemini AI setup** in the sidebar, paste your Gemini API key, keep the model as `gemini-2.5-flash`, and select **Test Gemini connection**.
3. Open **Support chat preview** while still signed in as Admin to test the Gemini-enhanced response flow. The Admin can change account roles from the Admin dashboard.
4. Create a separate customer account to test the customer-only view. Send a message that needs a person, then open **Human support queue** as Admin or sign in as a Support Agent.

The key pasted in the sidebar is held only in that browser session and is cleared when signing out. To enable Gemini for a separate customer login or a server deployment, set `LLM_API_KEY` and optionally `LLM_MODEL` in the process environment or a local `.env` file. Never commit `.env` or API keys.

## Database

SQLite is created automatically; no DB Browser or separate database server is required. Tables include registered users, conversations, messages, response feedback, escalations, audit/security events, agent logs, and the demo billing records. Back up the database file before moving or deleting it.

## Docker

```bash
docker compose up --build
```

The compose file works without a `.env` file. For Gemini, set `LLM_API_KEY` in your shell or a local `.env` file before starting Compose.

## Honest AI description

LangGraph coordinates the classifier and specialist support workflow. The specialist agents use the project's knowledge base and demo billing records. Gemini is an optional wording layer; it does not authorize refunds, modify accounts, or replace workflow routing. Do not report rule-based demo scores as Gemini accuracy.

## Agent Lab (staff and admin)
Sign in as Admin or Support Agent and open **Agent Lab**: Compare (single vs multi-agent, guard off vs on), Try to trick it, and Results.
Paste the Gemini key under **Gemini AI setup** in the sidebar (Admin) to use real AI agents there.
Customer chat uses the LangGraph workflow with the billing database. Lab scores are rule-based and measured on practice messages.

**Demo mode** (Agent Lab): one click runs seven scenarios (English, Hinglish, angry, attack, legal, out-of-scope). Each reply shows language, priority and, for handoffs, a brief for the human agent. The attack scoreboard counts what the guard stops. Results can be downloaded for the poster.

**Rulebook:** 30 entries. **Tests:** a practice set (rules tuned on it) and a separate held-out set (30 messages, not tuned on). `python -m core.evaluate` prints both.
**Alerts:** set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env` to get a message when the guard blocks an attack. **Deploy:** see `docs/DEPLOY.md`.

**Real AI agents in the customer chat:** with a Gemini key set by the Admin, every customer message goes through a classifier agent, specialist agents and a response agent. The workflow's verified account facts are passed to the agents as trusted facts. If the AI fails, the workflow's answer is shown instead.

**Look and feel:** ShopEase theme (`dashboard/theme.py`). **Glass Box:** after each customer message, a strip shows every agent step, guard result, sources and timing.
**Auto Red Team:** in Agent Lab, one click disguises every known attack ten ways and fires them at the guard, then reports what gets through before and after hardening. Run `python -m core.redteam` for the same report in the terminal.

**Fact-Check Agent:** every AI reply is verified by code (`core/factcheck.py`) before the customer sees it. It blocks numbers that are not in the cited rulebook entries, promises that a refund was already made, and links nobody provided; the rulebook answer is used instead. Agent Lab, Fact-Check, runs a "hallucination trap" with scripted bad replies and needs no API key.

**Impact Meter:** Agent Lab, Impact & Learning, turns message outcomes into business numbers (solved without a human, attacks blocked, estimated agent time and rupees saved). Only unanswered messages keep their text. "Load sample traffic" replays our practice messages and is clearly marked as sample data.

**Learning loop:** messages the rulebook could not answer are grouped into topics. An Admin writes the answer and approves it; the entry is saved in `database/kb_custom.json` and used from the next message. Nothing is added automatically.

**Red Team Arena:** in Agent Lab, judges enter their name and try to break the assistant; a shared leaderboard counts tries and breaches.
