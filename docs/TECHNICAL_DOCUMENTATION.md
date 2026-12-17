# SmartSupport AI Technical Documentation

This document describes the implementation currently present in the repository. The application is an educational demo with fictional data. It does not provide real-user authentication, call an LLM, or execute payments or refunds.

## 1. Runtime components

| Component | Implementation | Responsibility |
| --- | --- | --- |
| Streamlit frontend | `main.py`, `dashboard/app.py` | Displays customer chat, agent activity, and session analytics. |
| Session context | Streamlit session state and sidebar selection | Keeps chat history per selected fictional customer and supplies that selected ID to the workflow. |
| Input validation | `security/input_validation.py` | Requires non-empty text and enforces a 2,000-character limit at the workflow entry point. |
| LangGraph workflow | `workflow/graph.py` | Classifies each message, routes to specialist agents, joins their results, and returns a final response. |
| Classifier Agent | `agents/classifier.py` | Keyword-based multi-intent and escalation detection. |
| Technical Support Agent | `agents/technical_support.py` | Searches technical FAQ keywords in a local JSON file. |
| Billing Agent | `agents/billing.py` | Reads customer billing data, detects possible duplicate payments, and creates refund-review requests. |
| General Support Agent | `agents/general_support.py` | Searches the fictional company and subscription FAQ. |
| Response Agent | `agents/response.py` | Combines specialist findings without deriving new billing or technical facts. |
| SQLite access | `database/db.py` | Creates fictional tables and performs parameterized, customer-scoped database operations. |
| Local knowledge bases | `knowledge_base/*.json` | Store fictional FAQ questions, keywords, answers, and categories. |

## 2. Agents

### Classifier Agent

`classify_message()` compares normalized, whole-word and whole-phrase matches against keyword lists. It can return `technical`, `billing`, and `general` together, ordered by where their matched keywords first appear. If none match, it uses `general`. It also checks a separate list of human-escalation phrases. It does not call an LLM.

### Technical Support Agent

`TechnicalSupportAgent.answer_query()` reads `knowledge_base/technical_faq.json`, checks normalized query text against each FAQ's keywords, and selects the best score. A keyword match is required. If the file cannot be read or no keyword matches, it returns a fallback and does not invent a technical answer.

### Billing Agent

`BillingAgent` wraps the database module. Its operations retrieve a customer's subscription and payment history, flag same-amount successful payments within ten minutes, and create a `pending_review` refund request. Its database calls require customer and payment IDs and check that a payment belongs to the supplied customer.

The workflow uses the selected session `customer_id`; it does not extract a customer ID from chat text. The message may contain a payment ID for a refund-review request, but the Billing Agent checks that payment against the selected customer before inserting the request.

### General Support Agent

`GeneralSupportAgent.answer_query()` reads `knowledge_base/general_faq.json`. It ranks keyword matches and question-word overlap. When no suitable entry matches, it states that the FAQ does not contain the information and suggests human help.

### Response Agent

`ResponseAgent.compose_response()` orders the available specialist results by detected intent, extracts their provided answers or explanations, removes repeated sentences, and adds the human-support notice when escalation is required or specialist findings are unresolved. The customer's text and detected intents do not create facts in this response.

## 3. LangGraph workflow

The compiled `StateGraph` contains these nodes:

1. `classifier_node` classifies `customer_message` and stores the intents, escalation flag, and explanation.
2. `route_to_specialists` maps each intent to the matching specialist node. If there is no usable route, it chooses General Support.
3. `technical_support_node`, `billing_node`, and `general_support_node` call their existing agent implementations. They do not duplicate agent logic.
4. `response_node` runs after the selected specialist branches finish and passes their findings to the Response Agent.

### Conditional and parallel execution

The classifier's intent list controls a LangGraph conditional edge. When it returns multiple intents, the route returns multiple specialist node names and LangGraph executes those specialist nodes as parallel branches. Each branch writes to a distinct key in the reducer-backed `specialist_results` map (`technical`, `billing`, or `general`). The `response_node` is deferred so it joins after the selected specialist work completes.

### Shared state

The `SupportState` TypedDict uses these fields:

| Field | Purpose |
| --- | --- |
| `customer_message` | Validated message from the current request. |
| `customer_id` | Optional customer ID supplied by the demo session, not parsed from the message. |
| `intents` | Classifier's list of detected intents. |
| `escalation_required` | Whether human support was requested or indicated. |
| `classification_explanation` | Brief explanation of the keyword classification. |
| `technical_result` | Technical result materialized after the specialist join. |
| `billing_result` | Billing result materialized after the specialist join. |
| `general_result` | General support result materialized after the specialist join. |
| `specialist_results` | Reducer-backed dictionary that safely merges parallel specialists' separate result keys. |
| `final_response` | Combined customer-facing answer. |
| `agent_activity` | Reducer-backed list of agent names and short outcomes; it does not contain chat text. |
| `errors` | Reducer-backed list containing a node name and exception type, without exception details. |

## 4. Database schema

The default SQLite file is `database/smartsupport.db`. The Streamlit app initializes it with the fictional records in `database/db.py`. Tests use temporary database files.

### Tables

| Table | Important fields | Relationship and purpose |
| --- | --- | --- |
| `customers` | `customer_id` primary key, fictional name and email, subscription plan, account status | Parent record for each fictional demo customer. |
| `payments` | `payment_id` primary key, `customer_id` foreign key, amount, date, status, transaction reference | A customer's fictional payment records. |
| `refund_requests` | `request_id` primary key, `customer_id`, `payment_id`, reason, status, creation time | A review record tied to a payment belonging to that customer. |

`refund_requests` has a composite foreign key to `(payments.payment_id, payments.customer_id)` and a database `CHECK` constraint that only permits `request_status = 'pending_review'`. Foreign keys are enabled on connections. SQL uses placeholders and bound parameters for supplied values.

The demo customer selector returns only customer ID, fictional name, plan, and account status; it does not include customer email. The customer selector is not identity verification: a demo user can select any fictional record.

## 5. FAQ knowledge bases

- `knowledge_base/technical_faq.json` contains ten fictional technical entries, including application crashes, login, password resets, OTP, network errors, notifications, installation, updates, and account access.
- `knowledge_base/general_faq.json` contains ten fictional entries about the sample subscription service, account setup, devices, support hours, and related general questions.

Each entry has an ID, question, keywords, answer, and category. The FAQ files are local content; the agents do not query the internet or an external model. Answers and company details are fictional.

## 6. Input validation and trust boundaries

`run_support_workflow()` calls `validate_customer_message()` before invoking the graph. Validation requires a string containing non-whitespace text and limits it to 2,000 characters. The Streamlit chat widget uses the same maximum. The function preserves the message text; it does not attempt to detect or strip prompt-injection wording.

The current agents are deterministic and have no LLM prompt, function-calling interface, or privileged tools for a message to override. User text can influence keyword matching and the selected support route, but billing still receives the separate customer ID from session state. Database ID validators reject malformed IDs before queries.

This is demo context isolation, not real authentication. A production version would need verified identity and authorization before a customer ID could be trusted.

## 7. Error handling and activity

Each specialist node catches agent exceptions and returns a safe unavailable result, preserving successful results from other branches. Internal workflow errors contain only strings such as `technical_support: RuntimeError`; exception messages, stack traces, database paths, and credentials are not added to customer responses. The Response Agent has a generic fallback if response composition itself fails. The Streamlit page also uses a generic message if the workflow raises outside its node handling.

Agent activity contains the node name and a short status such as `completed`, `answered`, `possible_duplicate`, `failed`, or `skipped`; it does not log customer message text. The Agent Activity Monitor shows the latest workflow state for the currently selected demo customer.

## 8. Refund-review process

When a billing message contains `refund`, the workflow looks for a `PAY-####` payment ID. If no payment ID is supplied, it creates no request and says no refund was issued. If supplied, `BillingAgent` verifies the selected customer and that the payment belongs to that customer, then inserts a `refund_requests` row with `pending_review` status. The workflow does not approve the request or contact a payment provider.

The request reason is based on up to the first 500 characters of the customer's refund message and is stored in the fictional database for review. Do not enter real personal or payment information. There is no human review interface or actual refund integration in the current implementation.

## 9. Dashboard data

`dashboard/app.py` exposes three sidebar pages:

- **Customer Support:** per-demo-customer chat history in Streamlit session state. The history is not stored in SQLite.
- **Agent Monitor:** actual activity and result fields from the latest workflow run for the selected customer.
- **Admin Dashboard:** total queries, intent counts, and escalation counts derived from requests in the active Streamlit session. Pending refund-review count comes from SQLite.

Session query analytics reset when the Streamlit session ends. The Admin Dashboard has no role-based access control; it is suitable only for the fictional local demo.

## 10. Tests

Run the complete 64-test suite from the project root:

```powershell
python -m unittest discover -s tests -v
```

The test modules cover classifier, technical support, billing and database, general support, response composition, workflow routing and parallel execution, dashboard helpers, and security regression cases. Billing and workflow tests use temporary SQLite databases.

## 11. Current limitations

- There is no LLM or provider-independent model adapter; classification and FAQ retrieval are deterministic.
- There is no real customer login, authentication, or per-role authorization.
- All customer and payment information is fictional. The project must not be used with real payment data.
- Refund requests are records for human review only; no human review UI or financial operation is implemented.
- Conversation state and query analytics are session-memory only, not durable records.
- This documentation describes an educational project and does not establish production readiness or compliance.
