import asyncio
import json
from collections import deque
from time import monotonic

import httpx
import pytest

import app
from src.ai import propose

REQUEST = {
    "ai": True,
    "code": "def twice(x): return x+1",
    "language": "python",
    "filename": "example.py",
    "problem": "Double x",
    "review": "Adding one is incorrect.",
}
ANSWER = {
    "code": "def twice(x): return 2*x",
    "explanation": "Multiply instead of incrementing.",
    "time": "O(1)",
    "space": "O(1)",
    "test": "Input 4 should give 8.",
}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(app, "ai_requests", deque())
    monkeypatch.setenv("GOOGLE_API_KEY", "secret-placeholder")
    monkeypatch.delenv("GEMINI_MODELS", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)


def call(body, path="/api/solution"):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app.app), base_url="http://test"
        ) as client:
            return await client.post(path, json=body)

    return asyncio.run(run())


@pytest.mark.parametrize(
    "changes",
    [{"ai": False}, {"review": " "}, {"language": "invalid"}, {"problem": "x" * 5001}],
)
def test_explicit_request(changes):
    assert call(REQUEST | changes).status_code == 422
    assert not app.ai_requests


def test_standalone_review(monkeypatch):
    async def fail(*args, **kwargs):
        pytest.fail("Unsolicited solution")

    async def review(report, *args, **kwargs):
        return report | {"engine": "hybrid", "summary": "Demo"}

    monkeypatch.setattr(app, "propose", fail)
    monkeypatch.setattr(app, "enrich", review)
    body = {k: v for k, v in REQUEST.items() if k != "review"}
    assert call(body, "/api/review").json()["engine"] == "hybrid"
    assert len(app.ai_requests) == 1


def test_rate_limit_shared():
    app.ai_requests.extend([monotonic()] * 10)
    assert call(REQUEST).status_code == 429


@pytest.mark.parametrize("code", [ANSWER["code"], "", REQUEST["code"]])
def test_endpoint_and_fallback(monkeypatch, code):
    seen = []

    def google(req):
        payload = json.loads(req.content)
        assert "secret-placeholder" not in str(req.url)
        assert set(
            payload["generationConfig"]["responseJsonSchema"]["required"]
        ) == set(ANSWER)
        source = json.loads(payload["contents"][0]["parts"][0]["text"])
        assert source == {
            k: REQUEST[k] for k in ("code", "language", "problem", "review")
        }
        seen.append(req.url.path)
        reply = ANSWER | {"code": "def broken(" if len(seen) == 1 else code}
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(reply)}]}}]
            },
        )

    async def mock(*args):
        return await propose(*args, transport=httpx.MockTransport(google))

    monkeypatch.setattr(app, "propose", mock)
    r = call(REQUEST)
    assert r.status_code == 200
    assert r.json() == ANSWER | {"code": "" if code == REQUEST["code"] else code}
    assert len(seen) == 2 and seen[0] != seen[1]


def test_no_exposure(monkeypatch):
    async def mock(*args):
        return await propose(
            *args,
            transport=httpx.MockTransport(
                lambda req: httpx.Response(403, json={"message": "private"})
            ),
        )

    monkeypatch.setattr(app, "propose", mock)
    r = call(REQUEST)
    assert (
        r.status_code == 502
        and "private" not in r.text
        and "secret-placeholder" not in r.text
    )
