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
    [
        {"problem": "   "},
        {"ai": False},
        {"review": " "},
        {"language": "invalid"},
        {"problem": "x" * 5001},
    ],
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
        assert set(payload["generationConfig"]["responseJsonSchema"]["required"]) == (
            set(ANSWER) - {"code"}
        ) | {"lines"}
        source = json.loads(payload["contents"][0]["parts"][0]["text"])
        assert source == {
            k: REQUEST[k] for k in ("code", "language", "problem", "review")
        }
        seen.append(req.url.path)
        reply = ANSWER | {"code": "def broken(" if len(seen) == 1 else code}
        reply["lines"] = reply.pop("code").splitlines()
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
    assert len(seen) == (2 if code == ANSWER["code"] else 3)
    assert len(set(seen)) == len(seen)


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


@pytest.mark.parametrize("first", ["", "  ", REQUEST["code"], "def f("])
def test_next_model_can_return_a_real_solution(first):
    answers = iter([first, ANSWER["code"]])

    def google(req):
        reply = {**ANSWER, "lines": next(answers).splitlines()}
        del reply["code"]
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(reply)}]}}]
            },
        )

    result = asyncio.run(
        propose(
            REQUEST["code"],
            "python",
            "example.py",
            REQUEST["problem"],
            REQUEST["review"],
            httpx.MockTransport(google),
        )
    )
    assert result["data"].code == ANSWER["code"]
    assert [a["status"] for a in result["aiAttempts"]] == [
        "format" if first == "def f(" else "unchanged",
        "ok",
    ]


@pytest.mark.parametrize(
    ("reason", "status"), [("quota", 429), ("timeout", 504), ("configuration", 503)]
)
def test_solution_failure_details(monkeypatch, reason, status):
    async def mock(*args):
        return {"notice": "Try again.", "aiStatus": reason}

    monkeypatch.setattr(app, "propose", mock)
    r = call(REQUEST)
    assert r.status_code == status
    assert r.json() == {"detail": "Try again."}


def run_candidate(handler):
    return asyncio.run(
        propose(
            REQUEST["code"],
            REQUEST["language"],
            REQUEST["filename"],
            REQUEST["problem"],
            REQUEST["review"],
            httpx.MockTransport(handler),
        )
    )


def answer_with_lines(lines):
    data = {key: value for key, value in ANSWER.items() if key != "code"}
    raw = json.dumps({**data, "lines": lines})
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": "```json\n" + raw + "\n```"}]}}
            ]
        },
    )


def test_large_line_limit_only_enforced_locally(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "one")

    def google(req):
        config = json.loads(req.content)["generationConfig"]
        assert config["responseJsonSchema"]["properties"]["lines"] == {
            "type": "array",
            "items": {"type": "string"},
        }
        return answer_with_lines([ANSWER["code"]] + [""] * 2500)

    result = run_candidate(google)
    assert result["aiStatus"] == "format" and "data" not in result


def test_400_retries_same_model_with_plain_json_then_validates(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "one")
    requests = []

    def google(req):
        payload = json.loads(req.content)
        requests.append((req.url.path, payload))
        if len(requests) == 1:
            assert "responseJsonSchema" in payload["generationConfig"]
            return httpx.Response(
                400,
                json={
                    "error": {
                        "status": "INVALID_ARGUMENT",
                        "message": "Schema has too many states.",
                    }
                },
            )
        assert req.url.path == requests[0][0]
        assert payload["contents"] == requests[0][1]["contents"]
        assert payload["generationConfig"] == {"maxOutputTokens": 4096}
        assert '"lines"' in payload["systemInstruction"]["parts"][0]["text"]
        return answer_with_lines([ANSWER["code"]])

    result = run_candidate(google)
    assert result["data"].model_dump() == ANSWER
    assert [a["status"] for a in result["aiAttempts"]] == ["invalid_argument", "ok"]
    assert result["aiAttempts"][1]["mode"] == "plain"


def test_compatibility_retry_keeps_syntax_checks_and_model_order(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "first,second")
    seen = []

    def google(req):
        config = json.loads(req.content)["generationConfig"]
        seen.append(
            (req.url.path.split("/")[-1].split(":")[0], "responseJsonSchema" in config)
        )
        if len(seen) == 1:
            return httpx.Response(400, json={})
        return answer_with_lines(["def broken(" if len(seen) == 2 else ANSWER["code"]])

    result = run_candidate(google)
    assert seen == [("first", True), ("first", False), ("second", False)]
    assert result["data"].code == ANSWER["code"]
    assert result["aiAttempts"][1]["status"] == "format"


def test_repeated_400_is_bounded_and_private(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "first,second")
    result = run_candidate(
        lambda req: httpx.Response(
            400,
            json={"error": {"status": "INVALID_ARGUMENT", "message": "private-code"}},
        )
    )
    assert len(result["aiAttempts"]) == 3
    assert "HTTP 400" in result["notice"] and "private-code" not in str(result)
    assert "plain JSON" in result["notice"]


@pytest.mark.parametrize(
    "error",
    [
        {"status": "PERMISSION_DENIED"},
        {"status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]},
    ],
)
def test_no_compatibility_retry_for_credentials(error):
    result = run_candidate(lambda req: httpx.Response(400, json={"error": error}))
    assert result["aiStatus"] == "access" and len(result["aiAttempts"]) == 1
