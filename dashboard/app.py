"""Premium dark Streamlit pages for the SmartSupport AI demo."""

from pathlib import Path
from html import escape
from typing import Any
import uuid

import streamlit as st

from database import db
from dashboard.components import (
    apply_global_styles,
    render_brand,
    render_kpi_card,
    render_page_header,
    render_status,
)
from dashboard.metrics import summarize_requests
from security.input_validation import MAX_CUSTOMER_MESSAGE_LENGTH
from workflow.graph import create_support_workflow, run_support_workflow


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_DIR / "database" / "smartsupport.db"
PAGES = ("Customer Support", "Agent Monitor", "Admin Dashboard")
PAGE_ICONS = {
    "Customer Support": "◉",
    "Agent Monitor": "⌘",
    "Admin Dashboard": "▦",
}
AGENTS = (
    ("classifier", "Classifier Agent", "classifier", "✦"),
    ("technical_support", "Technical Support Agent", "technical", "⌁"),
    ("billing", "Billing Agent", "billing", "◇"),
    ("general_support", "General Support Agent", "general", "◌"),
    ("response", "Response Agent", "response", "↗"),
)
SUGGESTED_QUESTIONS = (
    "My application keeps crashing.",
    "I need help with my subscription.",
    "I think I was charged twice.",
    "I want to speak to human support.",
)


def _initialize_session() -> None:
    """Create chat and analytics storage on the first page load."""
    st.session_state.setdefault("conversations", {})
    st.session_state.setdefault("request_records", [])
    st.session_state.setdefault("latest_request_by_customer", {})


def _record_workflow_result(customer_id: str, state: dict[str, Any]) -> None:
    """Keep the actual workflow fields used by the monitor and session metrics."""
    record = {
        "customer_id": customer_id,
        "intents": list(state.get("intents", [])),
        "escalation_required": state.get("escalation_required"),
        "agent_activity": list(state.get("agent_activity", [])),
        "classification_explanation": state.get("classification_explanation", ""),
        "technical_result": state.get("technical_result"),
        "billing_result": state.get("billing_result"),
        "general_result": state.get("general_result"),
        "ticket_result": state.get("ticket_result"),
        "final_response": state.get("final_response", ""),
        "errors": list(state.get("errors", [])),
    }
    st.session_state.request_records.append(record)
    st.session_state.latest_request_by_customer[customer_id] = record


def _render_sidebar(customers: list[dict]) -> tuple[str, dict]:
    """Render navigation, the selected demo session, and its local history."""
    with st.sidebar:
        render_brand()
        st.markdown('<div class="ss-sidebar-section">Workspace</div>', unsafe_allow_html=True)
        page = st.radio(
            "Navigate",
            PAGES,
            format_func=lambda item: f"{PAGE_ICONS[item]}   {item}",
            label_visibility="collapsed",
            key="active_page",
        )
        st.divider()

        st.markdown('<div class="ss-sidebar-section">Demo customer</div>', unsafe_allow_html=True)
        customer_by_label = {
            f"{row['customer_id']} · {row['customer_name']}": row for row in customers
        }
        labels = list(customer_by_label)
        if not labels:
            st.error("No demo customer records are available.")
            st.stop()

        selected_label = st.selectbox(
            "Customer session",
            labels,
            label_visibility="collapsed",
            key="selected_demo_customer",
        )
        selected_customer = customer_by_label[selected_label]
        st.caption(
            f"{selected_customer['subscription_plan']} plan · "
            f"{selected_customer['account_status']} account"
        )

        customer_id = selected_customer["customer_id"]
        conversation = st.session_state.conversations.setdefault(customer_id, [])
        if st.button("＋  New Chat", type="primary", use_container_width=True):
            st.session_state.conversations[customer_id] = []
            st.rerun()

        st.caption("Fictional demo data · selection is not authentication")
        if page == "Customer Support":
            st.divider()
            st.markdown('<div class="ss-sidebar-section">Recent conversation</div>', unsafe_allow_html=True)
            if conversation:
                st.caption(f"{len(conversation)} messages in this session")
                for item in conversation[-4:]:
                    role_label = "You" if item["role"] == "user" else "SmartSupport"
                    snippet = item["content"].replace("\n", " ")
                    if len(snippet) > 72:
                        snippet = snippet[:69] + "…"
                    # st.text renders message text literally rather than as Markdown/HTML.
                    st.text(f"{role_label}: {snippet}")
            else:
                st.caption("Your questions and responses will appear here.")

        st.divider()
        st.caption("SmartSupport AI · Student project demo")

    return page, selected_customer


def _handle_customer_message(customer_id: str, message: str) -> None:
    """Invoke the existing workflow with the selected session ID."""
    conversation = st.session_state.conversations.setdefault(customer_id, [])
    conversation.append({"role": "user", "content": message})

    try:
        with st.spinner("Classifying your request and routing it to the right specialists…"):
            workflow = create_support_workflow(billing_db_path=DATABASE_PATH)
            state = run_support_workflow(
                workflow,
                customer_message=message,
                customer_id=customer_id,
                request_id=uuid.uuid4().hex,
            )
        answer = state.get("final_response") or (
            "I couldn't prepare a response for that message. A human support agent may need to help."
        )
        _record_workflow_result(customer_id, state)
    except Exception:
        # Do not show exception details or a stack trace in the customer interface.
        answer = (
            "I couldn't process that request right now. Please try again, "
            "or ask a human support agent for help."
        )
        failure_record = {
            "customer_id": customer_id,
            "intents": [],
            "escalation_required": None,
            "agent_activity": [],
            "classification_explanation": "",
            "technical_result": None,
            "billing_result": None,
            "general_result": None,
            "ticket_result": None,
            "final_response": answer,
            "errors": [],
        }
        st.session_state.request_records.append(failure_record)
        st.session_state.latest_request_by_customer[customer_id] = failure_record

    conversation.append({"role": "assistant", "content": answer})


def _render_welcome(customer_name: str, customer_id: str) -> None:
    st.markdown(
        '<div class="ss-welcome">'
        '<div class="ss-welcome-mark">✦</div>'
        '<div class="ss-welcome-title">How can I help you today?</div>'
        '<div class="ss-welcome-copy">Your intelligent support assistant, powered by specialized AI agents.</div>'
        f'<div class="ss-welcome-session">Demo session · {escape(customer_name)} · {escape(customer_id)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def _render_assistant_response(content: str) -> None:
    """Display the deterministic final response as a readable card."""
    st.markdown(
        f'<div class="ss-response-card">{escape(content)}</div>',
        unsafe_allow_html=True,
    )


def _render_chat_message(role: str, content: str) -> None:
    """Render an escaped, role-specific chat bubble."""
    if role == "user":
        st.markdown(
            '<div class="ss-chat-row ss-chat-user"><div class="ss-user-bubble">'
            f"{escape(content)}</div></div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="ss-chat-row ss-chat-assistant">'
            '<div class="ss-chat-avatar">✦</div>'
            f'<div class="ss-assistant-bubble">{escape(content)}</div></div>',
            unsafe_allow_html=True,
        )


def render_customer_support(customer: dict) -> None:
    customer_id = customer["customer_id"]
    conversation = st.session_state.conversations.setdefault(customer_id, [])
    render_page_header(
        "CUSTOMER WORKSPACE",
        "Customer Support",
        "Your support conversation, connected to the right specialist agents.",
        f"{customer_id} · {customer['customer_name']}",
    )

    if not conversation:
        _render_welcome(customer["customer_name"], customer_id)
        prompt_center = st.columns([1, 10, 1])[1]
        with prompt_center:
            st.markdown('<div class="ss-suggestion-title">Or start with a question</div>', unsafe_allow_html=True)
            first_row = st.columns(2)
            second_row = st.columns(2)
            for index, question in enumerate(SUGGESTED_QUESTIONS):
                target_row = first_row if index < 2 else second_row
                target_column = target_row[index % 2]
                with target_column:
                    if st.button(
                        f"✦  {question}",
                        key=f"suggestion_{customer_id}_{index}",
                        use_container_width=True,
                    ):
                        _handle_customer_message(customer_id, question)
                        st.rerun()

    for item in conversation:
        _render_chat_message(item["role"], item["content"])

    prompt = st.chat_input(
        "Message SmartSupport AI…",
        max_chars=MAX_CUSTOMER_MESSAGE_LENGTH,
        key=f"support_chat_{customer_id}",
    )
    if prompt and prompt.strip():
        _handle_customer_message(customer_id, prompt.strip())
        st.rerun()


def _activity_by_agent(record: dict) -> dict[str, str]:
    activity_by_name = {}
    for entry in record.get("agent_activity", []):
        agent_name, separator, outcome = entry.partition(":")
        if separator:
            activity_by_name[agent_name.strip()] = outcome.strip()
    return activity_by_name


def _render_agent_card(title: str, icon: str, status: str, detail: str = "") -> None:
    with st.container(border=True):
        left, right = st.columns([5, 2])
        with left:
            st.markdown(
                f'<div class="ss-agent-title">{escape(icon)} &nbsp; {escape(title)}</div>',
                unsafe_allow_html=True,
            )
            if detail:
                st.markdown(f'<div class="ss-agent-meta">{escape(detail)}</div>', unsafe_allow_html=True)
        with right:
            render_status(status)


def _render_result_details(agent_name: str, record: dict) -> None:
    """Show only the result actually recorded for this specialist."""
    if agent_name == "classifier":
        intents = record.get("intents", [])
        st.write("Detected intents:", ", ".join(intents) if intents else "None recorded")
        explanation = record.get("classification_explanation")
        if explanation:
            st.caption(explanation)
        escalation = record.get("escalation_required")
        if escalation is not None:
            st.write("Human escalation required:", "Yes" if escalation else "No")
    elif agent_name == "response":
        response = record.get("final_response")
        if response:
            _render_assistant_response(response)
    else:
        result_key = {
            "technical_support": "technical_result",
            "billing": "billing_result",
            "general_support": "general_result",
        }[agent_name]
        result = record.get(result_key)
        if result is not None:
            st.json(result)


def _get_agent_status(
    agent_key: str,
    result_key: str,
    actual_activity: dict[str, str],
    intents: list[str],
) -> str:
    """Use recorded activity first, otherwise describe only known routing facts."""
    status = actual_activity.get(agent_key)
    if status is not None:
        return status
    if agent_key in {"technical_support", "billing", "general_support"}:
        if result_key not in intents:
            return "Not selected for this request"
    return "No activity recorded"


def render_agent_monitor(customer: dict) -> None:
    customer_id = customer["customer_id"]
    render_page_header(
        "WORKFLOW OBSERVABILITY",
        "Agent Monitor",
        "Review the latest recorded workflow activity for this demo session.",
        customer_id,
    )
    record = st.session_state.latest_request_by_customer.get(customer_id)
    if not record:
        st.markdown(
            '<div class="ss-empty"><strong>No workflow activity yet</strong><br>'
            'Send a message from Customer Support to see the agents and results recorded here.</div>',
            unsafe_allow_html=True,
        )
        return

    actual_activity = _activity_by_agent(record)
    specialist_keys = {"technical_support", "billing", "general_support"}
    executed_specialists = [key for key in specialist_keys if key in actual_activity]
    intents = record.get("intents", [])

    summary_columns = st.columns([2, 2, 3])
    with summary_columns[0]:
        st.markdown("**Detected intents**")
        st.write(" · ".join(intents) if intents else "None recorded")
    with summary_columns[1]:
        st.markdown("**Escalation**")
        escalation = record.get("escalation_required")
        if escalation is None:
            st.write("Not recorded")
        else:
            st.write("Required" if escalation else "Not required")
    with summary_columns[2]:
        if len(executed_specialists) > 1:
            st.info(
                f"LangGraph routed this multi-intent request to {len(executed_specialists)} "
                "specialist branches in parallel. No execution timing is recorded."
            )
        elif len(executed_specialists) == 1:
            st.caption("One specialist branch was recorded for this request.")

    st.markdown("### Recorded execution")
    classifier_status = _get_agent_status(
        "classifier", "classifier", actual_activity, intents
    )
    _render_agent_card(
        "Classifier Agent",
        "✦",
        classifier_status,
        record.get("classification_explanation", ""),
    )
    if classifier_status != "No activity recorded":
        with st.expander("Inspect recorded classifier result"):
            _render_result_details("classifier", record)

    st.markdown("#### Specialist branches")
    if len(executed_specialists) > 1:
        st.caption("These selected branches were dispatched concurrently by LangGraph.")
    specialist_agents = [agent for agent in AGENTS if agent[0] in specialist_keys]
    specialist_columns = st.columns(3)
    for column, (agent_key, title, result_key, icon) in zip(
        specialist_columns, specialist_agents
    ):
        status = _get_agent_status(agent_key, result_key, actual_activity, intents)
        detail = (
            "Not selected by conditional intent routing."
            if status == "Not selected for this request"
            else ""
        )
        with column:
            _render_agent_card(title, icon, status, detail)
            if status not in {"Not selected for this request", "No activity recorded"}:
                with st.expander(f"Inspect {title.lower()} result"):
                    _render_result_details(agent_key, record)

    response_status = _get_agent_status("response", "response", actual_activity, intents)
    st.markdown("#### Final response")
    _render_agent_card("Response Agent", "↗", response_status)
    if response_status != "No activity recorded":
        with st.expander("Inspect response"):
            _render_result_details("response", record)

    if record.get("errors"):
        st.warning("A workflow node reported an error. Exception details are hidden.")


def _render_kpi_row(items: tuple[tuple[str, int | str, str], ...]) -> None:
    columns = st.columns(len(items))
    for column, (label, value, icon) in zip(columns, items):
        with column:
            render_kpi_card(label, value, icon)


def _render_support_tickets() -> None:
    """Show fictional ticket records and allow an explicit admin resolution action."""
    st.divider()
    st.markdown("### Support Tickets")
    st.caption("Tickets are created only for classifier-detected escalations.")
    try:
        tickets = db.list_support_tickets(DATABASE_PATH)
    except Exception:
        st.error("Support tickets could not be loaded from the local database.")
        return

    if not tickets:
        st.markdown(
            '<div class="ss-empty"><strong>No support tickets yet</strong><br>'
            'A ticket appears here when a workflow request is classified for human support.</div>',
            unsafe_allow_html=True,
        )
        return

    table_rows = [
        {
            "Ticket ID": ticket["ticket_id"],
            "Customer": ticket["customer_name"],
            "Customer ID": ticket["customer_id"],
            "Priority": ticket["priority"],
            "Status": ticket["status"],
            "Created": ticket["created_at"],
        }
        for ticket in tickets
    ]
    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    selected_ticket_id = st.selectbox(
        "View ticket details",
        [ticket["ticket_id"] for ticket in tickets],
        format_func=lambda ticket_id: next(
            f"{ticket_id} · {ticket['status']} · {ticket['priority']} priority"
            for ticket in tickets
            if ticket["ticket_id"] == ticket_id
        ),
        key="selected_support_ticket",
    )
    selected_ticket = next(
        ticket for ticket in tickets if ticket["ticket_id"] == selected_ticket_id
    )

    with st.container(border=True):
        st.markdown(f"#### Ticket {escape(selected_ticket['ticket_id'])}")
        detail_columns = st.columns(4)
        with detail_columns[0]:
            st.caption("Customer")
            st.write(escape(selected_ticket["customer_name"]))
        with detail_columns[1]:
            st.caption("Priority")
            st.write(selected_ticket["priority"])
        with detail_columns[2]:
            st.caption("Status")
            st.write(selected_ticket["status"])
        with detail_columns[3]:
            st.caption("Created")
            st.write(selected_ticket["created_at"])
        st.caption("Original customer message")
        st.text(selected_ticket["original_message"])

        if selected_ticket["status"] == "Open":
            if st.button(
                "Mark Resolved",
                key=f"resolve_{selected_ticket_id}",
                type="primary",
            ):
                try:
                    resolved = db.resolve_support_ticket(DATABASE_PATH, selected_ticket_id)
                except Exception:
                    st.error("The ticket status could not be updated.")
                else:
                    if resolved is None:
                        st.error("The selected ticket could not be found.")
                    else:
                        st.success(
                            f"Ticket {selected_ticket_id} marked Resolved. "
                            "No reply was sent to the customer."
                        )
                        st.rerun()
        else:
            st.info(
                "This ticket is marked Resolved. The ticket system does not record or imply a human reply."
            )


def render_admin_dashboard() -> None:
    render_page_header(
        "OVERVIEW",
        "Admin Dashboard",
        "A session-level view of support demand and pending review work.",
        "Fictional demo data",
    )
    summary = summarize_requests(st.session_state.request_records)
    try:
        pending_reviews: int | str = db.count_pending_refund_requests(DATABASE_PATH)
    except Exception:
        st.error("Pending refund-review requests could not be loaded from the local database.")
        pending_reviews = "Unavailable"

    _render_kpi_row((
        ("Total queries", summary["total_queries"], "◉"),
        ("Technical queries", summary["technical_queries"], "⌁"),
        ("Billing queries", summary["billing_queries"], "◇"),
    ))
    st.write("")
    _render_kpi_row((
        ("Escalations", summary["escalations"], "↗"),
        ("Pending refund reviews", pending_reviews, "◷"),
    ))

    st.write("")
    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.markdown("### Query volume by intent")
            st.caption("Counts are calculated from workflow results in this browser session.")
            if summary["total_queries"]:
                chart_data = {
                    "Intent": ["Technical", "Billing", "General"],
                    "Queries": [
                        summary["technical_queries"],
                        summary["billing_queries"],
                        summary["general_queries"],
                    ],
                }
                st.bar_chart(
                    chart_data,
                    x="Intent",
                    y="Queries",
                    color="#6366F1",
                    horizontal=True,
                )
            else:
                st.markdown(
                    '<div class="ss-empty"><strong>No query data yet</strong><br>'
                    'Intent metrics will populate as messages are processed in this session.</div>',
                    unsafe_allow_html=True,
                )
    with right:
        with st.container(border=True):
            st.markdown("### Review queue")
            if isinstance(pending_reviews, int) and pending_reviews:
                st.markdown(
                    '<div class="ss-status ss-status-neutral">Human review required</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(f"## {pending_reviews} pending request(s)")
                st.caption("These records remain pending. No refund has been issued.")
            elif pending_reviews == 0:
                st.markdown(
                    '<div class="ss-empty"><strong>Queue is clear</strong><br>'
                    'There are no pending refund-review requests in the local demo database.</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.caption("Review queue status is unavailable.")

    _render_support_tickets()

    st.caption(
        "Query metrics cover this Streamlit session and reset when it ends. Pending review count "
        "comes from SQLite. This demo has no admin roles or refund-approval interface."
    )


def _run_legacy_app() -> None:
    """Run the original fictional-data demo dashboard (staff-only)."""
    apply_global_styles()
    _initialize_session()

    try:
        db.initialize_database(DATABASE_PATH, seed_demo_data=True)
        customers = db.list_customers(DATABASE_PATH)
    except Exception:
        st.error("The local demo database could not be opened. Check the project folder and try again.")
        st.stop()

    page, selected_customer = _render_sidebar(customers)
    if page == "Customer Support":
        render_customer_support(selected_customer)
    elif page == "Agent Monitor":
        render_agent_monitor(selected_customer)
    else:
        render_admin_dashboard()


def run_app() -> None:
    """Authenticate users and route them to role-appropriate workspaces."""
    from database import platform
    from dashboard import platform_ui

    st.set_page_config(page_title="SmartSupport AI", page_icon="✦", layout="wide")
    platform.initialize(DATABASE_PATH)
    if platform_ui.render_first_admin_setup(DATABASE_PATH):
        return
    user = st.session_state.get("auth_user")
    if not user:
        platform_ui.render_login(DATABASE_PATH)
        return

    with st.sidebar:
        st.markdown("### ✦ SmartSupport AI")
        st.caption(f"{user['full_name']} · {user['role']}")
        if st.button("Sign out", use_container_width=True):
            st.session_state.pop("auth_user", None)
            st.session_state.pop("active_conversation", None)
            st.rerun()
        st.divider()
        if user['role'] == 'Customer':
            page = st.radio('Workspace', ['My Conversations'])
        elif user['role'] == 'Support Agent':
            page = st.radio('Workspace', ['Human Support Workspace'])
        else:
            page = st.radio('Workspace', ['Admin Dashboard', 'Human Support Workspace', 'Agent Monitor', 'Legacy Demo'])

    if page == 'My Conversations':
        platform_ui.render_customer(DATABASE_PATH, user)
    elif page == 'Human Support Workspace':
        platform_ui.render_agent(DATABASE_PATH, user)
    elif page == 'Admin Dashboard':
        platform_ui.render_admin(DATABASE_PATH, user)
    elif page == 'Agent Monitor':
        # Original monitor is retained, but its demo customer context is explicitly labelled.
        _run_legacy_app()
    elif page == 'Legacy Demo':
        _run_legacy_app()
