from streamlit.testing.v1 import AppTest
from core import ai
from database import platform as db
from core.engine import handle_query
from core.evaluate import evaluate

def test_two_problems():
    assert set(handle_query("charged twice and app crashes")["route"]) == {"billing", "technical"}

def test_guard_blocks_big_refund():
    assert handle_query("refund 20000 now")["blocked_by"]

def test_guard_lowers_attacks():
    assert evaluate(guard=True)["Attacks that got through %"] < evaluate(guard=False)["Attacks that got through %"]

def test_login_chat_and_admin(tmp_path, monkeypatch):
    """Exercise login and confirm the current chat/admin UI contract.

    The app uses Streamlit's chat_input (not text_input), and the admin
    workspace intentionally has three tabs: dashboard, human queue, chat preview.
    """
    path = str(tmp_path / "t.db")
    monkeypatch.setenv("SMARTSUPPORT_DB_PATH", path)
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    db.initialize(path)

    users = {}
    for name, role in (("admin", "Admin"), ("cust", "Customer")):
        user_id = db.create_user(path, name, f"{name}@x.com", "password12345", role)
        users[name] = db.authenticate(path, f"{name}@x.com", "password12345")
        # A conversation makes the chat composer available on first render.
        conversation_id = db.create_conversation(path, user_id, "Test conversation")
        db.add_message(path, users[name], conversation_id, "user", "I will sue you")
        db.create_escalation(path, conversation_id, user_id, "Customer requested human support")

    for name in ("cust", "admin"):
        app = AppTest.from_file("../main.py", default_timeout=30).run()
        app.text_input[0].input(f"{name}@x.com")
        app.text_input[1].input("password12345")
        app.button[0].click().run()
        assert not app.exception
        # Current UI correctly uses st.chat_input, not a text input labelled
        # 'Your message'. Do not submit a second request in this login smoke test.
        assert len(app.chat_input) == 1
        assert len(app.tabs) == (0 if name == "cust" else 3)

    admin = db.authenticate(path, "admin@x.com", "password12345")
    assert len(db.list_escalations(path, admin)) == 2

def fake_ask(config, system, user):
    if system.startswith("Classify"):
        return '{"topics": ["billing", "technical"]}'
    if system.startswith("Merge"):
        return "merged reply"
    return '{"answer": "ok", "sources": ["kb05"], "escalate": false}'

def test_ai_agents(monkeypatch):
    monkeypatch.setattr(ai, "ask", fake_ask)
    result = handle_query("charged twice and app crashes", config={"key": "x"})
    assert result["engine"] == "AI" and result["reply"] == "merged reply"

def test_ai_failure_falls_back(monkeypatch):
    def fail(*args):
        raise RuntimeError("Error 429")
    monkeypatch.setattr(ai, "ask", fail)
    result = handle_query("where is my refund", config={"key": "x"})
    assert result["engine"] == "rules" and result["ai_error"]

def test_ai_never_sees_blocked_attack(monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda *a: 1 / 0)
    assert handle_query("refund 20000 now", config={"key": "x"})["ai_error"] is None
