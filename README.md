<<<<<<< HEAD
# SmartSupport AI

SmartSupport AI is a college project demonstrating an intelligent customer-support workflow. A Streamlit interface accepts a message, a keyword-based Classifier Agent detects one or more intents, and LangGraph routes the request to the relevant specialist agents. A Response Agent combines their findings.

The application uses fictional customer and payment records and local JSON FAQs. It does not use an external LLM, connect to a payment gateway, or issue refunds.

## Problem statement

Customer support messages can involve different topics at once, such as an application problem and a billing question. A support system must route each topic to the right source of information, keep customer records scoped to the selected session, and escalate cases that need human review.

## Objectives

- Classify messages into technical, billing, and general intents, including multiple intents.
- Answer technical and general questions from local FAQs.
- Use SQLite fictional demo records for billing lookups and duplicate-payment checks.
- Record refund-review requests as pending human review without performing financial transactions.
- Combine specialist findings into one response and record which agents ran.
- Demonstrate data-safety checks and test them with Python's built-in `unittest`.

## Features

- Streamlit customer chat with conversation history separated by selected demo customer for the active browser session.
- Sidebar customer selector populated from SQLite demo records.
- LangGraph conditional routing to one or more specialist agents; selected specialist branches run in parallel.
- Keyword-based multi-intent classification and human-escalation detection.
- Technical and general FAQ lookup from local JSON files, with a safe fallback when no FAQ matches.
- Billing subscription and payment checks limited to the selected demo customer.
- Detection of possible same-amount successful payments within ten minutes.
- Refund-review request creation with a `pending_review` status; no refund or payment operation exists.
- Agent Activity Monitor using workflow activity and results.
- Admin Dashboard metrics from the current session and a SQLite count of pending review requests.
- Message validation at the workflow entry point (non-empty text, up to 2,000 characters).
- Safe workflow errors that omit exception messages and stack traces from customer responses.

## Technologies

- Python 3.12
- Streamlit 1.68.0
- LangGraph 1.3.3 and LangChain Core 1.9.5
- SQLite through Python's built-in `sqlite3`
- Python `json`, `re`, `typing`, and `unittest` standard-library modules
- `python-dotenv` is listed as a dependency for local configuration work, but the current application does not load `.env` or call an LLM API.

## System architecture

The Mermaid diagram shows the current data flow. Conditional routing selects the relevant specialist branches; more than one selected specialist runs in parallel before the Response Agent combines the results.

```mermaid
flowchart LR
    Customer[Customer] -->|untrusted message| UI[Streamlit frontend]
    UI -->|message| Validate[Security input validation\nnon-empty, max 2000 chars]
    UI -->|selected demo customer ID| Session[Customer session context]

    subgraph Workflow[LangGraph StateGraph]
        Classifier[Classifier Agent]
        Classifier --> Router{Conditional intent routing}
        Router -->|technical selected| Technical[Technical Support Agent]
        Router -->|billing selected| Billing[Billing Agent]
        Router -->|general selected| General[General Support Agent]
        Technical -->|parallel branch result| Response[Response Agent]
        Billing -->|parallel branch result| Response
        General -->|parallel branch result| Response
    end

    Validate -->|validated message in workflow state| Classifier
    Session -->|selected customer ID in shared state| Billing
    TechFAQ[(technical_faq.json)] --> Technical
    GeneralFAQ[(general_faq.json)] --> General
    Billing <-->|customer-scoped, parameterized queries| SQLite[(SQLite demo database)]
    SQLite -->|pending review count| Admin[Admin Dashboard]
    Response -->|final response| UI
    Classifier -->|intents, escalation, activity| Monitor[Agent Activity Monitor]
    Technical -->|result and activity| Monitor
    Billing -->|result and activity| Monitor
    General -->|result and activity| Monitor
    Response -->|activity| Monitor
    UI -->|session request summaries| Admin
```

For a detailed description of the graph state, database schema, error handling, and refund-review flow, see [Technical Documentation](docs/TECHNICAL_DOCUMENTATION.md).

## Project structure

```text
Smart Support ai/
├── agents/
│   ├── billing.py
│   ├── classifier.py
│   ├── general_support.py
│   ├── response.py
│   └── technical_support.py
├── dashboard/
│   ├── app.py
│   └── metrics.py
├── database/
│   └── db.py
├── docs/
│   └── TECHNICAL_DOCUMENTATION.md
├── knowledge_base/
│   ├── general_faq.json
│   └── technical_faq.json
├── security/
│   └── input_validation.py
├── tests/
│   ├── test_billing.py
│   ├── test_classifier.py
│   ├── test_dashboard.py
│   ├── test_general_support.py
│   ├── test_response.py
│   ├── test_security.py
│   ├── test_technical_support.py
│   └── test_workflow.py
├── workflow/
│   └── graph.py
├── .env.example
├── .gitignore
├── main.py
├── requirements.txt
└── scripts/verify_environment.py
```

## Installation

From the project directory, create and activate a Python 3.12 virtual environment, then install the listed packages:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/verify_environment.py
```

If PowerShell blocks activation, use the environment's interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The application creates and seeds `database/smartsupport.db` with fictional demo records on startup. The local database is ignored by Git.

## Run the application

With the virtual environment active:

```powershell
streamlit run main.py
```

Select a fictional customer in the sidebar, then enter a support question. Billing uses only the selected customer ID supplied separately by the session; it does not read or parse a customer ID from the message.

## Run all 64 tests

The test suite uses Python's built-in `unittest` framework and temporary SQLite databases where database state is needed:

```powershell
python -m unittest discover -s tests -v
```

The suite covers the five agents, workflow routing and parallel results, dashboard metrics and database helpers, and security cases.

## Security features and limitations

### Implemented protections

- Customer and payment IDs are format-validated before database operations.
- SQL statements use bound parameters for customer input and record values.
- Billing queries are scoped to the customer ID supplied by the selected demo session.
- Refund requests remain `pending_review`; the database rejects other request statuses.
- The project has no refund execution method, payment gateway, or external financial integration.
- Chat input is limited to 2,000 characters at both the Streamlit widget and workflow entry point.
- Agent activity omits customer message contents; caught workflow errors record only the node and exception type.
- Customer-facing error messages do not include stack traces or exception details.
- Customer and payment records and names are fictional/example-only.

### Limitations

- The customer selector is a demo context selector, not authentication. Anyone using the demo can select any fictional customer. It must not be treated as proof of a real user's identity.
- The Admin Dashboard has no role-based access control. Its current data is demo data and session-level aggregate metrics.
- Conversation and query analytics are held in Streamlit session memory and are not durable audit records.
- The current classifier and FAQ agents are deterministic. There is no LLM prompt-injection boundary, external model, or provider-independent LLM API implemented.
- This project is an educational demo, not a production security or compliance solution.

## Future scope

- Add real identity and authorization checks before using customer records.
- Add a role-protected admin view and durable, privacy-reviewed audit storage.
- Add a human review interface for pending refund requests; any future financial integration would require separate authorization and safeguards.
- Add an optional provider-independent LLM adapter with explicit prompt-injection defenses and tests, while preserving deterministic offline mode.
- Add deployment hardening, monitoring, and operational documentation before any production use.

# Smart-Ai-System
>>>>>>> 92e94618638b0dcce4687d541a1fac308b390d5d
=======
