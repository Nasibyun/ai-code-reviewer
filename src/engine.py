"""Source analysis and line-based patch validation. No source is executed."""

import ast
import importlib
import re
from collections import Counter
from functools import lru_cache

from tree_sitter import Language, Parser

from .cpp_rules import inspect_cpp
from .python_rules import inspect_python
from .rules import RULES, WEIGHTS

FUNCTIONS = {
    "function_definition",
    "function_declaration",
    "method_definition",
    "method_declaration",
    "function_item",
    "arrow_function",
    "function_expression",
    "lambda_expression",
}
LOOPS = {
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "enhanced_for_statement",
    "for_range_loop",
    "for_expression",
    "while_expression",
    "loop_expression",
}
BRANCHES = LOOPS | {
    "if_statement",
    "if_expression",
    "elif_clause",
    "case_statement",
    "switch_case",
    "except_clause",
    "catch_clause",
    "conditional_expression",
    "match_arm",
}
EXITS = {
    "return_statement",
    "throw_statement",
    "raise_statement",
    "continue_statement",
    "break_statement",
}
BLOCKS = {"block", "statement_block", "compound_statement", "statement_list"}


@lru_cache(maxsize=16)
def grammar(lang):
    module = {"csharp": "c_sharp", "tsx": "typescript"}.get(lang, lang)
    lib = importlib.import_module("tree_sitter_" + module)
    return Language(
        getattr(
            lib,
            "language_" + lang if lang in ("typescript", "tsx", "php") else "language",
        )()
    )


def parse(code, lang):
    if lang == "php" and "<?" not in code:
        code = "<?php " + code
    return Parser(grammar(lang)).parse(code.encode()).root_node


def syntax_ok(code, lang):
    if lang == "python":
        try:
            ast.parse(code)
        except (SyntaxError, ValueError, RecursionError):
            return False
        return True
    return not parse(code, lang).has_error


def make_patch(code, lang, edits):
    """Convert byte edits to a minimal line replacement, guarded by a reparse."""
    raw = code.encode()
    for a, b, value in sorted(edits, reverse=True):
        raw = raw[:a] + value.encode() + raw[b:]
    new = raw.decode()
    if new == code or not syntax_ok(new, lang):
        return None
    a, b = code.split("\n"), new.split("\n")
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    while min(len(a), len(b)) > start and a[-1] == b[-1]:
        a.pop()
        b.pop()
    if len(a) - start > 12 or len(b) - start > 16:
        return None
    return {"start": start + 1, "before": a[start:], "after": b[start:]}


def check_binary(node, line, lang, emit):
    a, op, b = node.children
    if op.end_byte - op.start_byte < 5 and b.end_byte - b.start_byte < 256:
        operator = op.text
        if operator in (b"/", b"//", b"%") and re.fullmatch(
            rb"0+(?:\.0+)?[uUlL]*", b.text
        ):
            emit("GEN001", line)
        elif operator in (b"==", b"!=", b"===", b"!==", b"<", b">", b"<=", b">="):
            if a.type in ("identifier", "variable_name") and a.text == b.text:
                emit("GEN006", line)
            elif (
                lang in ("javascript", "typescript", "tsx", "php")
                and operator in (b"==", b"!=")
                and b"null" not in (a.text, b.text)
            ):
                emit(
                    "GEN005",
                    line,
                    []
                    if lang == "php"
                    else [(op.start_byte, op.end_byte, operator.decode() + "=")],
                )


def check_node(node, kids, line, lang, emit):
    t = node.type
    if t in BLOCKS:
        for i, child in enumerate(kids):
            if child.type in EXITS:
                nxt = next((c for c in kids[i + 1 :] if "comment" not in c.type), None)
                if nxt and nxt.type not in (
                    "labeled_statement",
                    "function_declaration",
                    "case_statement",
                ):
                    emit("GEN002", nxt.start_point.row + 1)
                break
    elif (
        t
        in (
            "binary_expression",
            "binary_operator",
            "comparison_operator",
            "multiplicative_expression",
        )
        and node.child_count == 3
    ):
        check_binary(node, line, lang, emit)
    elif t == "catch_clause":
        body = node.child_by_field_name("body") or (kids[-1] if kids else None)
        if body and body.type in BLOCKS and not body.named_child_count:
            emit("GEN003", line)
    elif t == "assignment_expression" and lang in (
        "javascript",
        "typescript",
        "tsx",
        "c",
        "cpp",
        "php",
        "csharp",
    ):
        parent = node.parent
        if parent.type in ("condition_clause", "parenthesized_expression"):
            parent = parent.parent
        if (
            parent
            and parent.type in ("if_statement", "while_statement")
            and parent.child_by_field_name("condition") in (node, node.parent)
        ):
            emit("GEN004", line)
    elif lang in ("javascript", "typescript", "tsx"):
        if t == "debugger_statement":
            edits = (
                [(node.start_byte, node.end_byte, "")]
                if node.parent.type in ("program", "statement_block")
                else []
            )
            emit("JS001", line, edits)
        elif t == "variable_declaration" and node.child(0).type == "var":
            emit("JS002", line)
    elif (
        lang == "rust"
        and t == "field_expression"
        and kids
        and kids[-1].text == b"unwrap"
        and node.parent.type == "call_expression"
    ):
        emit("RS001", line)
    elif (
        lang == "kotlin"
        and t == "unary_expression"
        and node.child(node.child_count - 1).type == "!!"
    ) or (
        lang == "swift"
        and t == "postfix_expression"
        and kids
        and kids[-1].type == "bang"
    ):
        emit("NULL001", line)


def function_name(node):
    name = node.child_by_field_name("name")
    if not name and node.type == "arrow_function" and node.parent:
        name = node.parent.child_by_field_name("name")
    if not name:
        name = node.child_by_field_name("declarator")
        while name and name.child_by_field_name("declarator"):
            name = name.child_by_field_name("declarator")
    return name.text.decode()[:80] if name else "(anonymous)"


def walk_tree(code, lang, lines, emit):
    root = parse(code, lang)
    metrics = {
        "lines": len(lines) - (lines[-1] == ""),
        "functions": 0,
        "branches": 0,
        "loops": 0,
        "depth": 0,
    }
    functions = []
    stack = [(root, 0, None)]
    syntax_reported = False
    while stack:
        node, depth, function = stack.pop()
        t = node.type
        line = node.start_point.row + 1
        if node.is_error or node.is_missing:
            if lang != "python" and not syntax_reported:
                emit("SYN001", line)
                syntax_reported = True
            continue
        if lang == "cpp" and t == "function_definition":
            inspect_cpp(node, emit)
        if t in FUNCTIONS:
            depth = 0
            metrics["functions"] += 1
            function = {
                "name": function_name(node),
                "line": line,
                "lines": node.end_point.row - node.start_point.row + 1,
                "branches": 0,
                "depth": 0,
            }
            functions.append(function)
            if node.end_point.row - node.start_point.row >= 60:
                emit("GEN008", line)
        if t in BRANCHES:
            depth += 1
            metrics["branches"] += 1
            metrics["loops"] += int(t in LOOPS)
            metrics["depth"] = max(depth, metrics["depth"])
            if function is not None:
                function["branches"] += 1
                function["depth"] = max(function["depth"], depth)
            if depth == 4:
                emit("GEN007", line)
        kids = node.named_children
        check_node(node, kids, line, lang, emit)
        stack.extend((k, depth, function) for k in reversed(kids))
        if (
            node.has_error
            and lang != "python"
            and not syntax_reported
            and any(c.is_missing for c in node.children)
        ):
            syntax_reported = True
            emit("SYN001", line)
    functions.sort(key=lambda f: (-f["branches"], -f["depth"], -f["lines"]))
    return metrics, functions[:20]


def analyze(code, language, filename=""):
    lang = (
        "tsx"
        if language == "typescript" and filename.lower().endswith(".tsx")
        else language
    )
    lines = code.split("\n")
    issues = []
    seen = set()
    patches = 0

    def emit(rule, line, edits=None, detail=None):
        nonlocal patches
        line = max(1, min(line, len(lines)))
        if (rule, line, detail) in seen or len(issues) >= 101:
            return
        seen.add((rule, line, detail))
        item = RULES[rule]
        patch = None
        if edits and patches < 16:
            patches += 1
            patch = make_patch(code, lang, edits)
        issues.append(
            {
                "rule": rule,
                "line": line,
                "title": item.title,
                "category": item.category,
                "severity": item.severity,
                "detail": detail or item.detail,
                "advice": item.advice,
                "evidence": lines[line - 1],
                "patch": patch,
            }
        )

    if lang == "python":
        inspect_python(code, emit)
    metrics, functions = walk_tree(code, lang, lines, emit)
    return summarize(
        {
            "language": language,
            "metrics": metrics,
            "functions": functions,
            "issues": issues,
            "engine": "local",
            "notice": None,
        }
    )


def summarize(result):
    issues = result["issues"]
    issues.sort(key=lambda i: (-WEIGHTS[i["severity"]], i["line"]))
    result["truncated"] = len(issues) > 100 or result.get("truncated", False)
    result["issues"] = issues[:100]
    result["score"] = max(
        0, 100 - sum(WEIGHTS[i["severity"]] for i in result["issues"])
    )
    if any(i["rule"] == "SYN001" for i in result["issues"]):
        result["score"] = None
    return result


def compare(before, after):
    """Multiset matching keeps moved lines stable and counts repeated findings."""
    key = lambda i: (i["rule"], i["evidence"].strip())
    left = Counter(map(key, before))
    added = []
    for i in after:
        if left[key(i)]:
            left[key(i)] -= 1
        else:
            added.append(i)
    return added, sum(left.values())
