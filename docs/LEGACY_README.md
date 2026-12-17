# SmartSupport AI

SmartSupport AI is a Streamlit customer-support demonstration built around a five-agent LangGraph workflow and SQLite. This repository retains the original classifier, technical, billing, general-support and response agents, and adds persistent accounts and support operations.

## Included capabilities

- Original multi-intent classification and LangGraph specialist routing.
- Original fictional billing records, payment checks, refund-review requests and ticket workflow. No real payment or refund is executed.
- SQLite-backed registration and login with PBKDF2-HMAC-SHA256 password hashing.
- First-run administrator setup (shown only when the account database has no users).
- Customer, Support Agent and Admin roles with server-side authorization checks in `database/platform.py`.
- Persistent conversation records, message history and search, with customer ownership checks.
- Authenticated customer messages invoke the existing five-agent LangGraph workflow; assistant replies, agent activity and response times are persisted.
- Workflow-classified human-support requests automatically enter the escalation queue.
- Admin-only SQLite database inspector with safe table previews and CSV exports (password hashes are excluded).
- Human escalation queue with assignment/status updates for Support Agents and Admins.
- Per-response customer ratings and optional feedback.
- Admin user management, audit trail, security event review and analytics.
- Agent execution metrics storage and prompt-injection pattern alerts.

## Run locally

Python 3.12 is recommended.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run main.py
```

On first launch, create the administrator account. After that, customers can self-register. Support Agent and Admin accounts must be created or promoted by an Admin. Keep the SQLite database and backups private.

## Project layout

- `agents/`, `workflow/`: original LangGraph agents and workflow.
- `database/db.py`: original fictional billing and ticket database.
- `database/platform.py`: accounts, authorization, conversations, messages, feedback, escalations, audit and security event services.
- `dashboard/app.py`: authenticated application entry point and role routing.
- `dashboard/platform_ui.py`: account, customer, support and admin screens.
- `security/`: input validation helpers.
- `tests/`: original tests plus platform service tests.

## Integration and operational notes

The authenticated customer workspace invokes the original LangGraph workflow (classifier, technical support, billing, general support and response agents). Messages and assistant replies are persisted in SQLite. Per-agent execution durations and total response time are recorded for analytics, and workflow-classified requests requiring a human are added to the escalation queue. Suspected prompt-injection patterns are logged and blocked from the workflow.

Newly registered application accounts are not automatically linked to the repository's fictional billing customers. An Admin can establish a verified mapping in the Admin Dashboard under Billing account verification. The Billing Agent receives only that explicit mapping; it never guesses an account or exposes another customer's sample payments. The existing fictional billing demo remains available in the database for demonstration.

The Response Agent can optionally use the OpenAI Chat Completions API to polish specialist findings when `OPENAI_API_KEY` is configured in a local `.env` file. It is constrained to facts returned by specialist agents and falls back to the deterministic response if no key is configured or the API is unavailable. This optional external model incurs provider usage costs.

The Admin Dashboard includes a database inspector and CSV export for approved tables, so a separate SQLite browser is optional. Password hashes are deliberately excluded from the inspector. The local SQLite database is private and is excluded from Git; teammates running separate local copies have separate data stores. For shared team records, deploy one secured shared database service rather than copying a local SQLite file around.

The security layer includes prompt-injection pattern blocking and event logging, failed-login lockouts after repeated attempts, password hashing, role checks and a 30-minute idle session timeout. The prompt-injection monitor is a lightweight pattern detector, not a complete security boundary or model firewall. This remains a student/demo application, not a production-certified service. Before public deployment, put it behind HTTPS, configure a strong secret and secure host, add account recovery and email verification, automated encrypted backups, retention policies and independent security review.

## Shared team demo (single instance)

Copy `.env.example` to `.env`, configure any optional API key, then run `docker compose up --build`. Teammates should access the same deployed host URL. The named Docker volume persists SQLite records across container restarts. Do not expose the Streamlit port directly to the public internet without HTTPS/reverse-proxy protection. Never commit `.env` or database files.

## Tests

```bash
python -m unittest discover -s tests -v
```
