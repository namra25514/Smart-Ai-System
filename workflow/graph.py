"""LangGraph workflow connecting the five SmartSupport agents."""

from collections.abc import Mapping
from pathlib import Path
import operator
import re
from typing import Annotated, Any, TypedDict
import uuid
from time import perf_counter

from langgraph.graph import END, START, StateGraph

from agents.billing import BillingAgent
from agents.classifier import classify_message
from agents.general_support import GeneralSupportAgent
from agents.response import ResponseAgent
from agents.technical_support import TechnicalSupportAgent
from database import db
from security.input_validation import validate_customer_message


class SupportState(TypedDict, total=False):
    """Values shared between workflow nodes."""

    customer_message: str
    # The caller supplies this from trusted login or demo-session context.
    customer_id: str | None
    request_id: str
    skip_demo_ticket: bool
    intents: list[str]
    escalation_required: bool
    classification_explanation: str
    technical_result: dict[str, Any] | None
    billing_result: dict[str, Any] | None
    general_result: dict[str, Any] | None
    ticket_result: dict[str, Any] | None
    # Parallel specialists merge their named results into this reducer channel.
    specialist_results: Annotated[dict[str, Any], operator.or_]
    final_response: str
    # Reducers collect concurrent updates from specialist nodes safely.
    agent_activity: Annotated[list[str], operator.add]
    agent_timings: Annotated[dict[str, float], operator.or_]
    errors: Annotated[list[str], operator.add]


def classifier_node(state: SupportState) -> dict[str, Any]:
    """Classify the customer message and record the routing fields."""
    started = perf_counter()
    try:
        classification = classify_message(state.get("customer_message", ""))
        return {
            "intents": classification["intents"],
            "escalation_required": classification["escalation_required"],
            "classification_explanation": classification["explanation"],
            "agent_activity": ["classifier: completed"],
            "agent_timings": {"classifier": (perf_counter() - started) * 1000},
        }
    except Exception as error:
        # A classification problem still routes safely to General Support.
        return {
            "intents": ["general"],
            "escalation_required": False,
            "classification_explanation": "Classification was unavailable; using general support.",
            "agent_activity": ["classifier: failed"],
            "agent_timings": {"classifier": (perf_counter() - started) * 1000},
            "errors": [f"classifier_node: {type(error).__name__}"],
        }


def route_to_specialists(state: SupportState) -> list[str]:
    """Return every specialist node selected by the classifier."""
    node_by_intent = {
        "technical": "technical_support_node",
        "billing": "billing_node",
        "general": "general_support_node",
    }
    routes = [node_by_intent[intent] for intent in state.get("intents", [])
              if intent in node_by_intent]

    # The classifier normally supplies general as a fallback already.
    return routes or ["general_support_node"]


URGENT_TICKET_TERMS = (
    "urgent",
    "urgently",
    "asap",
    "immediately",
    "emergency",
    "critical",
    "fraud",
    "unauthorized",
    "hacked",
    "security breach",
    "unsafe",
)


def _support_ticket_priority(message: str) -> str:
    """Choose High only when a clear urgency or safety term appears."""
    normalized = " " + re.sub(r"[^a-z0-9]+", " ", message.casefold()).strip() + " "
    if any(f" {term} " in normalized for term in URGENT_TICKET_TERMS):
        return "High"
    return "Normal"


def _append_ticket_notice(response: str, ticket_result: dict[str, Any] | None) -> str:
    """Add truthful ticket details without suggesting a human has replied."""
    if not ticket_result:
        return response

    if ticket_result.get("ticket_id"):
        ticket_id = ticket_result["ticket_id"]
        ticket_status = ticket_result.get("ticket_status", "Open")
        priority = ticket_result.get("priority", "Normal")
        return (
            response
            + f"\n\nSupport ticket {ticket_id} — Status: {ticket_status}; "
            + f"Priority: {priority}. No human reply is recorded by this system."
        )

    if ticket_result.get("status") == "not_created":
        return (
            response
            + "\n\nYour request needs human support, but a ticket could not be created "
            "without a valid selected demo customer."
        )

    if ticket_result.get("status") == "error":
        return (
            response
            + "\n\nYour request needs human support, but ticket creation is unavailable right now."
        )

    return response


def _activity_outcome(result: Any) -> str:
    """Return a short outcome label without logging customer content."""
    if isinstance(result, Mapping):
        return str(result.get("status", "completed"))
    return "completed"


def _node_error(agent_name: str, exception: Exception) -> tuple[dict[str, str], str]:
    """Build a safe customer result and a minimal internal error entry."""
    safe_result = {
        "status": "error",
        "answer": f"{agent_name.replace('_', ' ').title()} is temporarily unavailable.",
    }
    # Store the exception type only. Do not expose stack traces or messages.
    safe_error = f"{agent_name}: {type(exception).__name__}"
    return safe_result, safe_error


def _run_billing_query(
    agent: BillingAgent, customer_id: str, customer_message: str
) -> dict[str, Any]:
    """Choose a safe Billing Agent operation based on the customer's request."""
    message = customer_message.casefold()

    # Create only a review request, and only when the customer named a payment ID.
    if "refund" in message:
        payment_match = re.search(r"\bPAY-[0-9]{4}\b", customer_message, re.IGNORECASE)
        if payment_match is None:
            return {
                "status": "missing_payment_id",
                "explanation": (
                    "A refund-review request was not created because a payment ID was not provided. "
                    "No refund has been issued."
                ),
            }
        return agent.create_refund_review_request(
            customer_id,
            payment_match.group(0),
            customer_message[:500],
        )

    # A duplicate question checks each payment for this customer, never other IDs.
    if any(term in message for term in ("duplicate", "twice", "double charge", "double-charged")):
        history = agent.get_payment_history(customer_id)
        if history.get("status") != "ok":
            return history

        for payment in history.get("payments", []):
            if payment.get("payment_status", "").casefold() not in {
                "paid", "completed", "successful"
            }:
                continue
            duplicate_result = agent.detect_duplicate_payments(
                customer_id, payment["payment_id"]
            )
            if duplicate_result.get("status") == "possible_duplicate":
                duplicate_ids = [
                    item["payment_id"]
                    for item in duplicate_result.get("possible_duplicates", [])
                ]
                payment_ids = ", ".join([payment["payment_id"], *duplicate_ids])
                explanation = duplicate_result.get("explanation", "")
                return {
                    "status": "possible_duplicate",
                    "explanation": f"{explanation} Related payment IDs: {payment_ids}.",
                }

        return {
            "status": "no_duplicate_found",
            "explanation": (
                f"{history.get('explanation', '')} "
                "No possible duplicate was found in this customer's payment records."
            ).strip(),
        }

    # For other billing questions, provide the existing subscription and history summaries.
    subscription = agent.get_subscription_info(customer_id)
    if subscription.get("status") != "ok":
        return subscription

    history = agent.get_payment_history(customer_id)
    if history.get("status") != "ok":
        return history

    return {
        "status": "ok",
        "explanation": (
            f"{subscription['explanation']} {history['explanation']}"
        ),
        "subscription_plan": subscription["subscription_plan"],
        "account_status": subscription["account_status"],
        "payment_count": len(history["payments"]),
    }


def create_support_workflow(
    *,
    technical_agent: Any | None = None,
    billing_agent: Any | None = None,
    general_agent: Any | None = None,
    response_agent: Any | None = None,
    billing_db_path: str | Path | None = None,
):
    """Build and compile the LangGraph support workflow.

    Agents can be injected for tests. The billing agent is created lazily so a
    missing customer ID never opens or initializes the billing database.
    """
    technical = technical_agent if technical_agent is not None else TechnicalSupportAgent()
    general = general_agent if general_agent is not None else GeneralSupportAgent()
    responder = response_agent if response_agent is not None else ResponseAgent()
    ticket_db_path = (
        Path(billing_db_path)
        if billing_db_path is not None
        else Path(__file__).resolve().parent.parent / "database" / "smartsupport.db"
    )

    def support_ticket_node(state: SupportState) -> dict[str, Any]:
        """Create a legacy demo ticket only when the caller explicitly enables it."""
        if state.get("skip_demo_ticket", False):
            return {"ticket_result": None}
        if not state.get("escalation_required", False):
            return {"ticket_result": None}

        customer_id = state.get("customer_id")
        if not isinstance(customer_id, str) or not re.fullmatch(
            r"CUST-[0-9]{3}", customer_id.strip(), re.IGNORECASE
        ):
            return {
                "ticket_result": {"status": "not_created"},
                "request_id": state.get("request_id") or uuid.uuid4().hex,
            }

        request_id = state.get("request_id") or uuid.uuid4().hex
        try:
            # Initialize the schema before creating a ticket, even when billing
            # was not one of the specialist branches selected for this message.
            db.initialize_database(ticket_db_path, seed_demo_data=True)
            ticket = db.create_support_ticket(
                ticket_db_path,
                customer_id,
                state.get("customer_message", ""),
                _support_ticket_priority(state.get("customer_message", "")),
                request_id,
            )
            if ticket is None:
                return {
                    "ticket_result": {"status": "not_created"},
                    "request_id": request_id,
                }

            return {
                "ticket_result": {
                    "status": "created",
                    "ticket_id": ticket["ticket_id"],
                    "ticket_status": ticket["status"],
                    "priority": ticket["priority"],
                    "created_at": ticket["created_at"],
                },
                "request_id": request_id,
            }
        except Exception as error:
            return {
                "ticket_result": {"status": "error"},
                "request_id": request_id,
                "errors": [f"support_ticket: {type(error).__name__}"],
            }

    def technical_support_node(state: SupportState) -> dict[str, Any]:
        started = perf_counter()
        try:
            result = technical.answer_query(state.get("customer_message", ""))
            return {
                "specialist_results": {"technical": result},
                "agent_activity": [f"technical_support: {_activity_outcome(result)}"],
                "agent_timings": {"technical_support": (perf_counter() - started) * 1000},
            }
        except Exception as error:
            result, safe_error = _node_error("technical_support", error)
            return {
                "specialist_results": {"technical": result},
                "agent_activity": ["technical_support: failed"],
                "agent_timings": {"technical_support": (perf_counter() - started) * 1000},
                "errors": [safe_error],
            }

    def billing_node(state: SupportState) -> dict[str, Any]:
        started = perf_counter()
        # customer_id comes only from graph/session state, never from the message.
        customer_id = state.get("customer_id")
        if not customer_id:
            result = {
                "status": "no_customer_context",
                "explanation": (
                    "Billing lookup was skipped because no authenticated or demo-session "
                    "customer ID was provided."
                ),
            }
            return {
                "specialist_results": {"billing": result},
                "agent_activity": ["billing: skipped (missing customer_id)"],
                "agent_timings": {"billing": (perf_counter() - started) * 1000},
            }

        if not isinstance(customer_id, str) or not re.fullmatch(
            r"CUST-[0-9]{3}", customer_id.strip(), re.IGNORECASE
        ):
            result = {
                "status": "invalid_customer_id",
                "explanation": "Billing lookup was skipped because the customer ID format is invalid.",
            }
            return {
                "specialist_results": {"billing": result},
                "agent_activity": ["billing: skipped (invalid customer_id)"],
                "agent_timings": {"billing": (perf_counter() - started) * 1000},
            }

        try:
            # Construct only after checking trusted customer context.
            agent = billing_agent if billing_agent is not None else BillingAgent(billing_db_path)
            result = _run_billing_query(
                agent, customer_id, state.get("customer_message", "")
            )
            return {
                "specialist_results": {"billing": result},
                "agent_activity": [f"billing: {_activity_outcome(result)}"],
                "agent_timings": {"billing": (perf_counter() - started) * 1000},
            }
        except Exception as error:
            result, safe_error = _node_error("billing", error)
            return {
                "specialist_results": {"billing": result},
                "agent_activity": ["billing: failed"],
                "agent_timings": {"billing": (perf_counter() - started) * 1000},
                "errors": [safe_error],
            }

    def general_support_node(state: SupportState) -> dict[str, Any]:
        started = perf_counter()
        try:
            result = general.answer_query(state.get("customer_message", ""))
            return {
                "specialist_results": {"general": result},
                "agent_activity": [f"general_support: {_activity_outcome(result)}"],
                "agent_timings": {"general_support": (perf_counter() - started) * 1000},
            }
        except Exception as error:
            result, safe_error = _node_error("general_support", error)
            return {
                "specialist_results": {"general": result},
                "agent_activity": ["general_support: failed"],
                "agent_timings": {"general_support": (perf_counter() - started) * 1000},
                "errors": [safe_error],
            }

    def response_node(state: SupportState) -> dict[str, Any]:
        started = perf_counter()
        specialist_results = state.get("specialist_results", {})
        ticket_result = state.get("ticket_result")

        try:
            final_response = responder.compose_response(
                original_message=state.get("customer_message", ""),
                detected_intents=state.get("intents", []),
                specialist_results=specialist_results,
                escalation_required=state.get("escalation_required", False),
            )
            final_response = _append_ticket_notice(final_response, ticket_result)
            return {
                "final_response": final_response,
                "technical_result": specialist_results.get("technical"),
                "billing_result": specialist_results.get("billing"),
                "general_result": specialist_results.get("general"),
                "ticket_result": ticket_result,
                "agent_activity": ["response: completed"],
                "agent_timings": {"response": (perf_counter() - started) * 1000},
            }
        except Exception as error:
            # Keep traces and exception text in the internal error field only.
            safe_error = f"response_node: {type(error).__name__}"
            return {
                "final_response": (
                    "Hello, I'm sorry, but I couldn't combine the support findings. "
                    "A human support agent may need to help."
                ),
                "technical_result": specialist_results.get("technical"),
                "billing_result": specialist_results.get("billing"),
                "general_result": specialist_results.get("general"),
                "ticket_result": ticket_result,
                "agent_activity": ["response: failed"],
                "agent_timings": {"response": (perf_counter() - started) * 1000},
                "errors": [safe_error],
            }

    graph = StateGraph(SupportState)
    graph.add_node("classifier_node", classifier_node)
    graph.add_node("support_ticket_node", support_ticket_node)
    graph.add_node("technical_support_node", technical_support_node)
    graph.add_node("billing_node", billing_node)
    graph.add_node("general_support_node", general_support_node)
    # Deferred execution joins whichever specialist branches were selected.
    graph.add_node("response_node", response_node, defer=True)

    graph.add_edge(START, "classifier_node")
    graph.add_edge("classifier_node", "support_ticket_node")
    graph.add_conditional_edges("support_ticket_node", route_to_specialists)
    graph.add_edge("technical_support_node", "response_node")
    graph.add_edge("billing_node", "response_node")
    graph.add_edge("general_support_node", "response_node")
    graph.add_edge("response_node", END)

    return graph.compile()


def run_support_workflow(
    workflow: Any,
    customer_message: str,
    customer_id: str | None = None,
    request_id: str | None = None,
    skip_demo_ticket: bool = False,
) -> SupportState:
    """Invoke a compiled workflow using an ID from trusted session context."""
    customer_message = validate_customer_message(customer_message)
    request_id = request_id or uuid.uuid4().hex
    return workflow.invoke(
        {
            "customer_message": customer_message,
            "customer_id": customer_id,
            "request_id": request_id,
            "skip_demo_ticket": skip_demo_ticket,
            "agent_activity": [],
            "agent_timings": {},
            "errors": [],
            "specialist_results": {},
        }
    )
