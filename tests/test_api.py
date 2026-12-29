import asyncio
import json

import httpx
import pytest

from app import app
from src.ai import enrich
from src.engine import analyze


def api(method, path, **kwargs):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as c:
            return await c.request(method, path, **kwargs)

    return asyncio.run(run())


@pytest.mark.parametrize(
    "code", ["", "  ", "\x00", "a" * 3001, "ok\n" * 2500, "a\n" * 40000]
)
def test_limits(code):
    r = api("POST", "/api/review", json={"code": code})
    assert r.status_code == 422


def test_private_static_paths():
    for path in ("/static/app.py", "/static/.env", "/assets/app.py", "/src/engine.py"):
        assert api("GET", path).status_code == 404
    assert api("POST", "/run", json={"code": "pass"}).status_code == 404


def test_server():
    assert api("GET", "/health").json()["status"] == "ok"
    assert len(api("GET", "/api/config").json()["languages"]) == 12
    r = api("POST", "/review", json={"code": "x=1/0\r\n"})
    assert r.json()["issues"][0]["evidence"] == "x=1/0"
    assert "no-store" in r.headers["cache-control"]
    assert (
        api("POST", "/review", json={"code": "a", "language": "invalid"}).status_code
        == 422
    )


def test_ai_no_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    r = api("POST", "/api/review", json={"code": "x=1/0", "ai": True}).json()
    assert r["engine"] == "local" and r["notice"] and r["issues"]


@pytest.mark.parametrize(
    ("line", "evidence", "edit", "expected"),
    [
        (1, "x=1", "x=2", "patch"),
        (1, "x=1", "x=", "advice"),
        (5, "x=1", "x=2", "ignored"),
        (1, "wrong", "x=2", "ignored"),
    ],
)
def test_model_validation(line, evidence, edit, expected, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "placeholder")

    def fake(req):
        assert "placeholder" not in str(req.url)
        response = {
            "summary": "Summary",
            "complexity": "Linear",
            "issues": [
                {
                    "line": line,
                    "evidence": evidence,
                    "severity": "medium",
                    "title": "Check value",
                    "detail": "Sample finding",
                    "advice": "Review carefully",
                    "replacement": edit,
                }
            ],
        }
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(response)}]}}]
            },
        )

    r = asyncio.run(
        enrich(
            analyze("x=1", "python"),
            "x=1",
            "",
            httpx.MockTransport(fake),
            problem="Set x to 2",
        )
    )
    assert r["engine"] == "hybrid"
    if expected == "ignored":
        assert not r["issues"]
    else:
        assert bool(r["issues"][0]["patch"]) == (expected == "patch")


@pytest.mark.parametrize("status", [200, 429, 500])
def test_provider_failure(status, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "placeholder")
    r = asyncio.run(
        enrich(
            analyze("x=1/0", "python"),
            "x=1/0",
            "",
            httpx.MockTransport(lambda req: httpx.Response(status, json={})),
        )
    )
    assert r["engine"] == "local" and r["score"] == 90 and r["notice"]


def test_syntax_skips_remote_call(monkeypatch):
    async def unexpected(*args, **kwargs):
        raise AssertionError("Remote request on invalid syntax")

    monkeypatch.setattr("app.enrich", unexpected)
    report = api(
        "POST",
        "/api/review",
        json={"code": "class Test {", "language": "python", "ai": True},
    ).json()
    assert report["score"] is None and report["aiStatus"] == "skipped"
