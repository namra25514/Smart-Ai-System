import io, json, urllib.error
from core import ai


class FakeResponse(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def reply(text):
    return FakeResponse(json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode())


def test_default_model_is_the_one_that_works():
    assert ai.settings("k", "")["model"] in ("gemini-flash-latest", __import__("os").getenv("LLM_MODEL"))


def test_model_404_retries_with_default(monkeypatch):
    seen = []
    def fake(request, timeout=0):
        model = request.full_url.split("/models/")[1].split(":")[0]
        seen.append(model)
        if model == "wrong-model":
            raise urllib.error.HTTPError("u", 404, "nf", {}, None)
        return reply("OK")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    assert ai.ask({"key": "k", "model": "wrong-model", "base": ai.BASE}, "s", "u") == "OK"
    assert seen == ["wrong-model", ai.DEFAULT_MODEL]


def test_network_failure_becomes_readable_error(monkeypatch):
    def fake(request, timeout=0): raise urllib.error.URLError("down")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    try:
        ai.ask({"key": "k", "model": ai.DEFAULT_MODEL, "base": ai.BASE}, "s", "u")
        assert False
    except RuntimeError as e:
        assert "internet" in str(e)


def test_engine_falls_back_to_rules_when_ai_fails(monkeypatch):
    from core.engine import handle_query
    monkeypatch.setattr(ai, "ask", lambda *a: (_ for _ in ()).throw(RuntimeError("Error 429: free limit reached")))
    r = handle_query("I was charged twice", config={"key": "k"})
    assert r["engine"] == "rules" and r["ai_error"] and r["reply"]


def test_native_request_shape_and_thinking_retry(monkeypatch):
    bodies = []
    def fake(request, timeout=0):
        body = json.loads(request.data)
        bodies.append(body)
        assert request.get_header("X-goog-api-key") == "k"
        if "thinkingConfig" in body["generationConfig"]:
            raise urllib.error.HTTPError("u", 400, "bad", {}, None)
        return reply("fine")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    assert ai.ask({"key": "k", "model": ai.DEFAULT_MODEL, "base": ai.BASE}, "sys", "hello") == "fine"
    assert len(bodies) == 2 and bodies[1]["system_instruction"]["parts"][0]["text"] == "sys"
