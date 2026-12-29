"""Regression cases for local diagnosis, paired edits and remote failure states."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from src.ai import enrich
from src.engine import analyze

SOURCE = (Path(__file__).parent / "fixtures" / "coverage.cpp").read_text()


@pytest.mark.parametrize(
    ("total", "counter"), [("sum", "ans"), ("coverage", "added"), ("s", "count")]
)
def test_prefix_counter_pair(total, counter):
    source = (
        SOURCE.replace("sum", total)
        .replace("ans", counter)
        .replace("minLights", "events")
    )
    review = analyze(source, "cpp")
    assert [(i["rule"], i["line"]) for i in review["issues"]] == [
        ("CPP002", 23),
        ("CPP001", 6),
    ]
    patch = review["issues"][0]["patch"]
    lines = source.split("\n")
    pos = patch["start"] - 1
    assert lines[pos : pos + len(patch["before"])] == patch["before"]
    lines[pos : pos + len(patch["before"])] = patch["after"]
    new = "\n".join(lines)
    assert new == source.replace(total + "++;", counter + "++;").replace(
        "return " + total + ";", "return " + counter + ";"
    )
    assert not analyze(new, "cpp")["issues"]


@pytest.mark.parametrize(
    "source",
    [
        SOURCE.replace("int ans = 0;", ""),
        SOURCE.replace("sum++;", "ans++;"),
        SOURCE.replace("int ans = 0;", "int ans = 0, other = 0;"),
        SOURCE.replace("sum += d[i];", "sum = d[i];"),
        SOURCE.replace("sum++;", "if (i > 0) sum++;"),
        SOURCE.replace("return sum;", "return ans;"),
    ],
)
def test_ambiguous_cases_do_not_get_a_paired_edit(source):
    assert not any(i["rule"] == "CPP002" for i in analyze(source, "cpp")["issues"])


@pytest.mark.parametrize(
    "code",
    [
        "int f(){ [[maybe_unused]] int ignored = 0; return 2; }",
        "int f(){int taken = 1; return taken;}",
        "int f(){int x=0; return x;} int g(){int x=0; return x;}",
    ],
)
def test_unused_exclusions(code):
    assert not analyze(code, "cpp")["issues"]


def test_syntax_failure_no_score():
    assert analyze(SOURCE, "python")["score"] is None


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, "access"),
        (403, "access"),
        (404, "model"),
        (429, "quota"),
        (503, "service"),
        (200, "format"),
    ],
)
def test_provider_reason(monkeypatch, status, kind):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake")

    def fake(req):
        return httpx.Response(status, json={"message": "PRIVATE_PROVIDER_MESSAGE"})

    report = asyncio.run(
        enrich(analyze(SOURCE, "cpp"), SOURCE, "test.cpp", httpx.MockTransport(fake))
    )
    assert report["aiStatus"] == kind and report["engine"] == "local"
    assert "PRIVATE_PROVIDER_MESSAGE" not in str(report)
    assert report["issues"][0]["rule"] == "CPP002"


def test_timeout(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake")

    def fake(req):
        raise httpx.ReadTimeout("simulated")

    report = asyncio.run(
        enrich(analyze("a=1", "python"), "a=1", "", httpx.MockTransport(fake))
    )
    assert report["aiStatus"] == "timeout"


def test_context_and_partial_response(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake")

    def fake(req):
        body = json.loads(req.content)
        source = json.loads(body["contents"][0]["parts"][0]["text"])
        assert source["problem"] == "add two"
        assert source["lines"] == [[1, "def plus(x):"], [2, "    return x + 1"]]
        assert body["generationConfig"]["responseJsonSchema"]
        result = {
            "summary": "Check the required increment.",
            "complexity": "O(1)",
            "issues": [
                {
                    "line": 2,
                    "title": "Wrong increment",
                    "evidence": "return x + 1",
                    "detail": "One short.",
                    "advice": "Add two.",
                    "severity": "high",
                    "replacement": "    return x + 2",
                },
                {"line": 999},
            ],
            "tests": [{"input": "0", "expected": "2", "trace": "0 + 1 gives 1."}],
        }
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(result)}]}}]
            },
        )

    code = "def plus(x):\n    return x + 1"
    report = asyncio.run(
        enrich(
            analyze(code, "python"),
            code,
            "",
            httpx.MockTransport(fake),
            problem="add two",
        )
    )
    assert report["aiStatus"] == "partial" and report["engine"] == "hybrid"
    assert report["tests"][0]["expected"] == "2"
    assert report["issues"][0]["patch"]["before"] == ["    return x + 1"]
