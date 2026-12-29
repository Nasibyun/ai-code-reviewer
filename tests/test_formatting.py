"""Regressions from the compressed maxProduct suggestion."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx
import pytest

from src import formatting
from src.ai import enrich, propose
from src.engine import analyze

FIXTURES = Path(__file__).parent / "fixtures"
ORIGINAL = (FIXTURES / "product.cpp").read_text()
COMPACT = (FIXTURES / "compact_product.txt").read_text().strip()


def reply(content):
    return httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": json.dumps(content)}]}}]},
    )


def test_compact_source():
    pretty = formatting.format_code(COMPACT, "cpp")
    assert len(pretty.splitlines()) >= 20
    assert "\npublic:\n    long long maxProduct(vector<int>& nums) {" in pretty
    assert "\n        for (int num : nums) {\n            if" in pretty
    assert formatting.format_code(pretty, "cpp") == pretty
    assert "return max(max1 * max2, min1 * min2);" in pretty


@pytest.mark.parametrize(
    ("lang", "text", "kept"),
    [
        (
            "cpp",
            'class A{public: void f(){for(int i=0;i<5;i++){puts("a ; { b }");}}};',
            '"a ; { b }"',
        ),
        (
            "cpp",
            'int f(){ auto s=R"delim({a; b}\\n)delim"; /* ; */ return 1; }',
            'R"delim({a; b}\\n)delim"',
        ),
        (
            "c",
            "int f(int n){for(int i=0;i<n;i++){n-=2;}return n;}",
            "for (int i = 0; i < n; i++)",
        ),
        ("java", "class A{int f(int n){if(n<0){return -1;}return n;}}", "return -1;"),
        (
            "cpp",
            "#include <vector>\n#include <algorithm>\nint f(){return 10;}",
            "#include <vector>\n#include <algorithm>",
        ),
    ],
)
def test_real_formatter(lang, text, kept):
    formatted = formatting.prepare_solution(text, lang)
    assert kept in formatted
    assert "\n" in formatted


def test_mutated_literal_rejected(monkeypatch):
    def bad(*args, **kwargs):
        return subprocess.CompletedProcess([], 0, stdout=b"int f(){return 3;}")

    monkeypatch.setattr(subprocess, "run", bad)
    with pytest.raises(formatting.FormatError, match="tokens"):
        formatting.format_code("int f(){return 2;}", "cpp")


def test_missing_formatter_fails_closed_on_compact_output(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(formatting.FormatError):
        formatting.prepare_solution(COMPACT, "cpp")
    assert "100000" in formatting.prepare_solution(ORIGINAL, "cpp")


def test_no_contract_no_rewrite():
    def fail(req):
        pytest.fail("An ambiguous rewrite was sent to the provider")

    result = asyncio.run(
        propose(
            ORIGINAL,
            "cpp",
            "example.cpp",
            " ",
            "Remove the scale.",
            httpx.MockTransport(fail),
        )
    )
    assert result["aiStatus"] == "context" and "data" not in result


def test_ungrounded_review(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake")

    def google(req):
        return reply(
            {
                "summary": "Possibly a pair-product problem",
                "complexity": "O(n log n)",
                "issues": [
                    {
                        "line": 7,
                        "evidence": "long long x = 100000;",
                        "title": "Arbitrary hardcoded scalar",
                        "severity": "high",
                        "detail": "Unnecessary constant.",
                        "advice": "Remove it.",
                        "replacement": "long long x = 1;",
                    }
                ],
                "tests": [
                    {
                        "input": "[-10,-20,5,3]",
                        "expected": "200",
                        "trace": "Assumed pair product",
                    }
                ],
            }
        )

    base = analyze(ORIGINAL, "cpp")
    score = base["score"]
    report = asyncio.run(
        enrich(base, ORIGINAL, "example.cpp", httpx.MockTransport(google))
    )
    assert report["score"] == score and not report["hasProblem"]
    assert len(report["observations"]) == 1
    assert "patch" not in report["observations"][0]
    assert not report["tests"] and not any(i["rule"] == "AI" for i in report["issues"])


def test_flattened_reply_and_removed_interface(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake")
    monkeypatch.setenv("GEMINI_MODELS", "one,two")
    calls = []

    def google(req):
        calls.append(req.url.path)
        answer = (
            COMPACT
            if len(calls) == 2
            else COMPACT.replace("maxProduct", "wrongFunction")
        )
        return reply(
            {
                "lines": [answer],
                "time": "O(n)",
                "space": "O(1)",
                "explanation": "Keep the top two and bottom two values.",
                "test": "For [-10,-20,5,3], expect 200.",
            }
        )

    result = asyncio.run(
        propose(
            ORIGINAL,
            "cpp",
            "test.cpp",
            "Return the largest product of two distinct entries. Values are in [-100,100].",
            "Check the product",
            httpx.MockTransport(google),
        )
    )
    assert len(calls) == 2
    assert result["data"].code == formatting.format_code(COMPACT, "cpp")
