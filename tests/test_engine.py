import pytest

from src.engine import analyze, compare, syntax_ok
from src.rules import LANGUAGES


@pytest.mark.parametrize(
    ("lang", "code"),
    list(
        zip(
            LANGUAGES,
            [
                "x=1/0",
                "let x = 1/0;",
                "let x: number = 1/0;",
                "int a=1/0;",
                "int a=1/0;",
                "class A { int a=1/0; }",
                "package main\nvar a = 1/0\n",
                "fn f(){let a = 1/0;}",
                "class C{int a=1/0;}",
                "<?php $a=1/0;",
                "val a = 1/0",
                "let a = 1/0",
            ],
            strict=True,
        )
    ),
)
def test_division_all_languages(lang, code):
    report = analyze(code, lang)
    assert [i["rule"] for i in report["issues"]] == ["GEN001"]
    assert report["score"] == 90


@pytest.mark.parametrize(
    ("lang", "code", "rule"),
    [
        ("python", "def f(x=[]):\n    return x", "PY001"),
        ("python", "def f(*, café={}):\n    return café", "PY001"),
        ("python", "if café==None: pass", "PY003"),
        ("python", "x = sum([i for i in items])", "PY004"),
        ("javascript", "function fn(){ debugger; }", "JS001"),
        ("typescript", "const x: boolean = y != 7;", "GEN005"),
    ],
)
def test_fix_reparses_removes_finding(lang, code, rule):
    i = analyze(code, lang)["issues"][0]
    assert i["rule"] == rule
    patch = i["patch"]
    a = patch["start"] - 1
    b = a + len(patch["before"])
    lines = code.split("\n")
    assert lines[a:b] == patch["before"]
    lines[a:b] = patch["after"]
    new = "\n".join(lines)
    assert syntax_ok(new, lang)
    assert not analyze(new, lang)["issues"]


@pytest.mark.parametrize(
    ("lang", "code", "rule"),
    [
        ("python", "def f():\n    try: pass\n    except: pass", "PY002"),
        ("python", "d={1:2,1:3}", "PY005"),
        ("python", "async def f():\n    time.sleep(3)", "PY006"),
        ("python", 'assert (x, "error")', "PY007"),
        ("python", "for x in xs:\n    if x in [1,2,3,4,5,6]: pass", "PY008"),
        ("python", "import decimal", "PY009"),
        ("python", "def f():\n    return 1\n    print(2)", "GEN002"),
        ("java", "class A { void f(){ try{}catch(Exception e){} } }", "GEN003"),
        ("cpp", "int main(){if(x=0) return 1;}", "GEN004"),
        ("go", "package main\nfunc f(){if x==x {}}", "GEN006"),
        ("javascript", "var x;", "JS002"),
        ("rust", "fn f(){x.unwrap();}", "RS001"),
        ("kotlin", "fun f(){ println(x!!) }", "NULL001"),
        ("swift", "func f(){ print(x!) }", "NULL001"),
        ("python", "def f(:", "SYN001"),
        ("javascript", "function f( {", "SYN001"),
        ("python", "def f():\n" + "    x=1\n" * 60, "GEN008"),
        ("javascript", "if (x){while(i){if(y){if(z){}}}}", "GEN007"),
    ],
)
def test_rules(lang, code, rule):
    assert rule in [i["rule"] for i in analyze(code, lang)["issues"]]


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("python", 's="x==None" # x=1/0'),
        ("javascript", '// debugger;\nconst s="var x=1/0"'),
        ("javascript", "if(x == null) f();"),
        ("cpp", "int main(){return 0;}"),
        ("python", "async def foo(xs):\n    return sum([x async for x in xs])"),
    ],
)
def test_avoids_false_positives(lang, code):
    assert not analyze(code, lang)["issues"]


def test_no_fix_when_docstring_at_risk():
    assert (
        analyze('def f(x=[]):\n    "Description"\n    return x', "python")["issues"][0][
            "patch"
        ]
        is None
    )


def test_multiset_comparison():
    old = analyze("a=1/0\nb=1/0", "python")["issues"]
    new = analyze("\n\nb=1/0\nb=1/0", "python")["issues"]
    added, resolved = compare(old, new)
    assert resolved == 1 and [i["line"] for i in added] == [4]


def test_truncation():
    r = analyze("x=1/0\n" * 120, "python")
    assert r["truncated"] and len(r["issues"]) == 100 and r["score"] == 0


def test_nested_branches_stay_in_scope():
    code = "def outer(a):\n    if a:\n        def inner(b):\n            if b:\n                if a: return b\n        return inner(a)\n"
    result = analyze(code, "python")
    assert [(f["name"], f["branches"], f["depth"]) for f in result["functions"]] == [
        ("inner", 2, 2),
        ("outer", 1, 1),
    ]


def test_cpp_function_names():
    r = analyze("int main(){return 0;}", "cpp")
    assert r["functions"][0]["name"] == "main"
