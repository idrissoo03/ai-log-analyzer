import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app

client = TestClient(app)
LINE = "2026-12-19T10:00:00Z ERROR database timeout from 10.0.0.5 user bob@example.com"


@pytest.fixture(autouse=True)
def mock_llm(monkeypatch):
    monkeypatch.setenv("MOCK_LLM", "true")


def use_fake_llm(monkeypatch, handler):
    """Real LLM code path, with the network replaced by `handler`."""
    real_client = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: real_client(
        transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("MOCK_LLM", "false")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_analyze_groups_masks_and_explains():
    response = client.post("/analyze", json=[LINE, LINE, "INFO ok"])
    assert response.status_code == 200
    assert response.json() == [{
        "category": "database", "count": 2,
        "message": "ERROR database timeout from <ip> user <email>",
        "explanation": "Mock explanation.", "suggestion": "Mock suggestion."}]


def test_no_errors_gives_empty_list():
    assert client.post("/analyze", json=["INFO ok"]).json() == []


@pytest.mark.parametrize("body", [[], {"logs": []}, [1, 2], ["x" * 2001], ["ERROR x"] * 1001])
def test_invalid_input_is_rejected(body):
    assert client.post("/analyze", json=body).status_code == 422


def test_oversized_body_is_rejected():
    assert client.post("/analyze", json=["x" * 2000] * 600).status_code == 413


def test_llm_receives_only_masked_text(monkeypatch):
    sent = []

    def handler(request):
        sent.append(request.content.decode())
        return reply(json.dumps({"explanation": "why", "suggestion": "fix"}))

    use_fake_llm(monkeypatch, handler)
    incident = client.post("/analyze", json=[LINE]).json()[0]
    assert (incident["explanation"], incident["suggestion"]) == ("why", "fix")
    assert json.loads(sent[0])["response_format"] == {"type": "json_object"}
    assert "<ip>" in sent[0] and "10.0.0.5" not in sent[0] and "bob@" not in sent[0]


@pytest.mark.parametrize("response", [
    httpx.Response(500), reply("not json"), reply('{"explanation": "only one key"}'),
])
def test_bad_llm_answer_gives_null(monkeypatch, response):
    use_fake_llm(monkeypatch, lambda request: response)
    result = client.post("/analyze", json=[LINE])
    assert result.status_code == 200
    assert result.json()[0]["explanation"] is None and result.json()[0]["suggestion"] is None


def test_llm_timeout_gives_null(monkeypatch):
    async def slow(request):
        await llm.asyncio.sleep(1)
        return reply("{}")

    use_fake_llm(monkeypatch, slow)
    monkeypatch.setenv("LLM_TIMEOUT", "0.05")
    assert client.post("/analyze", json=[LINE]).json()[0]["explanation"] is None


def test_only_the_most_frequent_incidents_call_the_llm():
    logs = [f"ERROR code {n}" for n in range(25)]
    explained = [i["explanation"] for i in client.post("/analyze", json=logs).json()]
    assert explained.count(None) == 15 and len(explained) == 25


@pytest.mark.parametrize("body", [rb'["ERROR secret-value \ud800"]', b'["ERROR secret-value'])
def test_rejected_input_is_not_echoed(body):
    response = client.post("/analyze", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422 and "secret-value" not in response.text


def test_metrics_count_requests_and_incidents():
    client.post("/analyze", json=[LINE])
    text = client.get("/metrics").text
    assert 'http_requests_total{path="/analyze",status="200"}' in text
    assert 'incidents_total{category="database"}' in text and "llm_seconds_count" in text


def test_logs_are_json_with_ids_and_without_log_content(capsys):
    response = client.post("/analyze", json=["ERROR secret-marker"])
    entry = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert entry["request_id"] == response.headers["X-Request-ID"] and len(entry["trace_id"]) == 32
    assert "secret-marker" not in json.dumps(entry)


def test_llm_failure_is_counted(monkeypatch):
    use_fake_llm(monkeypatch, lambda request: httpx.Response(500))
    before = llm.LLM_FAILURES._value.get()
    client.post("/analyze", json=[LINE])
    assert llm.LLM_FAILURES._value.get() == before + 1


def test_security_headers():
    headers = client.get("/health").headers
    assert headers["cross-origin-resource-policy"] == "same-origin" and headers["cache-control"] == "no-store"
