import io, json, urllib.error
from core import ai


class FakeResponse(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def reply(text):
    return FakeResponse(json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode())


def compatible_reply(text):
    return FakeResponse(json.dumps({"choices": [{"message": {"content": text}}]}).encode())


def test_default_model_is_the_one_that_works():
    assert ai.settings("k", "")["model"] in ("gemini-flash-latest", __import__("os").getenv("LLM_MODEL"))


def test_model_404_retries_with_default(monkeypatch):
    seen = []
    def fake(request, timeout=0):
        model = json.loads(request.data)["model"]
        seen.append(model)
        if model == "wrong-model":
            raise urllib.error.HTTPError("u", 404, "nf", {}, io.BytesIO(b'{"error":{"message":"model missing"}}'))
        return compatible_reply("OK")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    assert ai.ask({"key": "k", "model": "wrong-model", "base": ai.BASE}, "s", "u") == "OK"
    assert seen == ["wrong-model", ai.DEFAULT_MODEL]


def test_configured_openai_compatible_endpoint_and_model_are_used(monkeypatch):
    seen = {}
    def fake(request, timeout=0):
        seen["url"] = request.full_url
        seen["authorization"] = request.get_header("Authorization")
        seen["body"] = json.loads(request.data)
        return compatible_reply("OK")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    config = {"key": "secret-key", "model": "configured-model", "base": ai.BASE}

    assert ai.ask(config, "system", "user") == "OK"
    assert seen["url"] == ai.BASE + "chat/completions"
    assert seen["authorization"] == "Bearer secret-key"
    assert seen["body"] == {"model": "configured-model", "temperature": 0,
                            "messages": [{"role": "system", "content": "system"},
                                         {"role": "user", "content": "user"}]}


def test_http_error_includes_safe_google_details_without_credentials(monkeypatch):
    api_key = "secret-key-value"
    body = json.dumps({"error": {"code": 503, "status": "UNAVAILABLE",
                                  "message": f"Backend busy; credential {api_key}"}}).encode()
    def fake(request, timeout=0):
        raise urllib.error.HTTPError(request.full_url, 503, "Service Unavailable", {}, io.BytesIO(body))
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)

    try:
        ai.ask({"key": api_key, "model": ai.DEFAULT_MODEL, "base": ai.BASE}, "s", "u")
        assert False, "Expected a readable HTTP error"
    except RuntimeError as error:
        assert "Error 503 (UNAVAILABLE)" in str(error)
        assert "Backend busy" in str(error)
        assert api_key not in str(error)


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
    native_base = "https://generativelanguage.googleapis.com/v1beta/"
    bodies = []
    def fake(request, timeout=0):
        body = json.loads(request.data)
        bodies.append(body)
        assert request.get_header("X-goog-api-key") == "k"
        if "thinkingConfig" in body["generationConfig"]:
            raise urllib.error.HTTPError("u", 400, "bad", {}, None)
        return reply("fine")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    assert ai.ask({"key": "k", "model": ai.DEFAULT_MODEL, "base": native_base}, "sys", "hello") == "fine"
    assert len(bodies) == 2 and bodies[1]["system_instruction"]["parts"][0]["text"] == "sys"
