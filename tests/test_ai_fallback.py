import asyncio
import json

import httpx
import pytest

from src import ai
from src.engine import analyze

KEY = "fake-private-value"
CODE = "x=1/0"
REVIEW = json.dumps({"summary": "Check division.", "complexity": "O(1)", "issues": []})


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", KEY)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_MODELS", raising=False)


def result(handler):
    report = asyncio.run(
        ai.enrich(
            analyze(CODE, "python"),
            CODE,
            "file.py",
            httpx.MockTransport(handler),
            problem="divide",
        )
    )
    assert KEY not in str(report)
    assert report["issues"][0]["evidence"] == CODE
    return report


def ok(text=REVIEW):
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]}
    )


@pytest.mark.parametrize("failure", ["slow", "read", "bad JSON", 404, 429, 503, 504])
def test_next_model_after_failure(monkeypatch, failure):
    seen = []
    normal_timeout = ai.ATTEMPT_SECONDS
    if failure == "slow":
        monkeypatch.setattr(ai, "ATTEMPT_SECONDS", 0.05)

    async def google(req):
        assert req.headers["x-goog-api-key"] == KEY
        assert KEY not in str(req.url)
        seen.append(req.url.path)
        source = json.loads(json.loads(req.content)["contents"][0]["parts"][0]["text"])
        assert source["problem"] == "divide" and source["lines"] == [[1, CODE]]
        if len(seen) == 1:
            if failure == "slow":
                # Only the intentionally stalled request needs a short deadline.
                monkeypatch.setattr(ai, "ATTEMPT_SECONDS", normal_timeout)
                await asyncio.sleep(1)
            if failure == "read":
                raise httpx.ReadTimeout("mock")
            if failure == "bad JSON":
                return ok("invalid")
            return httpx.Response(failure, json={})
        return ok()

    report = result(google)
    assert seen == [
        f"/v1beta/models/{name}:generateContent" for name in ai.DEFAULT_MODELS[:2]
    ]
    assert report["engine"] == "hybrid" and report["aiStatus"] == "complete"
    assert not report.get("notice")
    assert report["aiAttempts"][-1]["status"] == "ok"


@pytest.mark.parametrize(
    "status,body",
    [
        (401, {}),
        (403, {}),
        (400, {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}),
        (200, {"promptFeedback": {"blockReason": "SAFETY"}}),
        (200, {"candidates": [{"finishReason": "SAFETY"}]}),
    ],
)
def test_no_retry_on_denial(status, body):
    report = result(lambda req: httpx.Response(status, json=body))
    assert len(report["aiAttempts"]) == 1
    assert report["aiStatus"] in {"blocked", "access"}


def test_total_deadline(monkeypatch):
    monkeypatch.setattr(ai, "TOTAL_SECONDS", 0.05)

    async def hang(req):
        await asyncio.sleep(1)
        raise AssertionError("Missed deadline")

    report = result(hang)
    assert report["engine"] == "local" and report["aiStatus"] == "timeout"
    assert len(report["aiAttempts"]) == 1


def test_order_and_gemma(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-flash-latest")
    assert ai.model_order()[0] == "gemini-flash-latest"
    monkeypatch.setenv(
        "GEMINI_MODELS",
        "gemini-flash-lite-latest, gemini-flash-lite-latest,gemma-4-26b-a4b-it",
    )
    assert ai.model_order() == ["gemini-flash-lite-latest", "gemma-4-26b-a4b-it"]

    def fake(req):
        if "gemma-" not in req.url.path:
            raise httpx.ReadTimeout("mock")
        payload = json.loads(req.content)
        assert "systemInstruction" not in payload
        assert "responseJsonSchema" not in payload["generationConfig"]
        return ok("```json\n" + REVIEW + "\n```")

    assert result(fake)["engine"] == "hybrid"


def test_exhaustion_preserves_diagnostics():
    def fake(req):
        raise httpx.ReadTimeout(KEY)

    report = result(fake)
    assert report["engine"] == "local"
    assert all(name in report["notice"] for name in ai.DEFAULT_MODELS)
    assert len(report["aiAttempts"]) == len(ai.DEFAULT_MODELS)


def test_bad_model_config(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "../bad")
    assert (
        result(lambda req: pytest.fail("Unexpected request"))["aiStatus"]
        == "configuration"
    )
