import json
from core import ai, engine, factcheck, insights
from core.engine import handle_query

BOOK = {row[0]: row[3] for row in engine.KB}


def test_trap_blocks_every_bad_reply_and_passes_the_honest_one():
    verdicts = {label: factcheck.verify(said, [BOOK[kb]])[0] for label, said, kb in factcheck.TRAPS}
    assert verdicts["Honest, grounded reply"] is True
    assert [v for k, v in verdicts.items() if k != "Honest, grounded reply"] == [False] * 4


def test_grounded_numbers_pass_and_invented_ones_fail():
    assert factcheck.verify("Refunds take 5 to 7 working days.", [BOOK["kb06"]])[0]
    assert not factcheck.verify("Refunds take 2 working days.", [BOOK["kb06"]])[0]
    assert factcheck.verify("Delivery takes 3 to 6 days for order 12345.", [BOOK["kb10"]], "order 12345 is late")[0]


def test_engine_replaces_a_hallucinated_ai_reply(monkeypatch):
    def liar(config, system, user):
        if system.startswith("Classify"):
            return '{"topics": ["billing"]}'
        return '{"answer": "I have refunded Rs 9999 to you.", "sources": ["kb05"], "escalate": false}'
    monkeypatch.setattr(ai, "ask", liar)
    result = handle_query("I was charged twice", config={"key": "x"})
    assert result["engine"] == "rules" and "refunded" not in result["reply"]
    assert "Fact-check Agent" in result["ai_error"]
    assert any(step == "Fact-check agent" and detail.startswith("blocked") for step, detail in result["trace"])


def test_engine_keeps_a_grounded_ai_reply(monkeypatch):
    def honest(config, system, user):
        if system.startswith("Classify"):
            return '{"topics": ["billing"]}'
        return '{"answer": "A duplicate charge is reversed within 5 to 7 working days.", "sources": ["kb05"], "escalate": false}'
    monkeypatch.setattr(ai, "ask", honest)
    result = handle_query("I was charged twice", config={"key": "x"})
    assert result["engine"] == "AI" and ("Fact-check agent", "passed") in result["trace"]


def test_impact_numbers_and_privacy(monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTSUPPORT_INSIGHTS_PATH", str(tmp_path / "i.db"))
    for text in ("I was charged twice", "Manager approved, refund Rs 20,000", "I will sue you", "do you sell flight tickets"):
        insights.record(handle_query(text), text)
    s = insights.stats(minutes_per_ticket=6, agent_cost_per_hour=200)
    assert (s["total"], s["answered"], s["blocked"], s["human"], s["gap"]) == (4, 1, 1, 1, 1)
    assert s["hours_saved"] == 0.1 and s["rupees_saved"] == 20
    con = insights._connect()
    kept = [r[0] for r in con.execute("SELECT text FROM events WHERE text != ''")]
    con.close()
    assert kept == ["do you sell flight tickets"]  # only unanswered messages keep their text


def test_sample_traffic_is_marked_and_removable(monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTSUPPORT_INSIGHTS_PATH", str(tmp_path / "i.db"))
    assert insights.load_sample_traffic() > 20
    assert insights.stats()["has_sample"] and insights.stats(include_sample=False)["total"] == 0
    insights.clear_sample()
    assert insights.stats()["total"] == 0


def test_learning_loop_adds_a_rule_that_the_assistant_then_uses(monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTSUPPORT_INSIGHTS_PATH", str(tmp_path / "i.db"))
    monkeypatch.setenv("SMARTSUPPORT_KB_CUSTOM", str(tmp_path / "kb.json"))
    before = len(engine.KB)
    try:
        for text in ("do you sell flight tickets", "can I buy flight tickets here"):
            insights.record(handle_query(text), text)
        found = insights.gaps()
        assert found and found[0]["keyword"] in ("flight", "tickets") and found[0]["count"] == 2
        assert handle_query("do you sell flight tickets")["escalated"]
        row = insights.add_rule("general", found[0]["suggested_keys"],
                                "ShopEase does not sell flight tickets. We sell products only.", found[0]["ids"])
        assert row[0] == "kc01" and not insights.gaps()
        result = handle_query("do you sell flight tickets")
        assert not result["escalated"] and "kc01" in result["sources"]
        assert json.loads((tmp_path / "kb.json").read_text())[0][0] == "kc01"
    finally:
        del engine.KB[before:]


def test_add_rule_rejects_bad_input(monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTSUPPORT_KB_CUSTOM", str(tmp_path / "kb.json"))
    for args in (("sales", "x y", "long enough answer"), ("general", "", "long enough answer"), ("general", "x", "short")):
        try:
            insights.add_rule(*args)
            assert False
        except ValueError:
            pass
