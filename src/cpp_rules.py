"""Conservative C++ checks using syntax and local identifier references.

These are hints, not a substitute for compiler name resolution or execution.
"""

from collections import Counter
from collections.abc import Iterator

from tree_sitter import Node


def descendants(root: Node) -> Iterator[Node]:
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def field(node, name):
    return node.child_by_field_name(name) if node else None


def line(node):
    return node.start_point.row + 1


def first_expression(stmt):
    if stmt.type == "expression_statement" and stmt.named_child_count:
        return stmt.named_child(0)
    return None


def inspect_cpp(fn, emit):
    body = field(fn, "body")
    if not body or body.has_error:
        return
    nodes = list(descendants(body))
    # Only issue a suggestion when the identifier is unique across the body.
    counts = Counter(n.text for n in nodes if n.type == "identifier")
    candidates = []
    for node in nodes:
        if node.type != "init_declarator" or node.parent.type != "declaration":
            continue
        name = field(node, "declarator")
        value = field(node, "value")
        kind = field(node.parent, "type")
        if not name or name.type != "identifier" or counts[name.text] != 1:
            continue
        if not kind or kind.type not in {"primitive_type", "sized_type_specifier"}:
            continue
        if b"maybe_unused" in node.parent.text or b"volatile" in node.parent.text:
            continue
        spelling = name.text.decode()
        emit(
            "CPP001",
            line(name),
            detail=f"“{spelling}” is initialized here but never referenced in this function. Check whether another variable was updated or returned by mistake.",
        )
        if (
            node.parent.parent == body
            and value
            and value.text == b"0"
            and kind.text
            in {b"int", b"long", b"long long", b"unsigned", b"unsigned int"}
        ):
            candidates.append(name)
    if len(candidates) != 1:
        return
    statements = [s for s in body.named_children if s.type != "comment"]
    if len(statements) < 2 or statements[-1].type != "return_statement":
        return
    ret = statements[-1].named_child(0)
    loop = statements[-2]
    if (
        not ret
        or ret.type != "identifier"
        or loop.type not in {"for_statement", "while_statement"}
    ):
        return
    if candidates[0].start_byte > loop.start_byte:
        return
    inspect_running_total(loop, ret, candidates[0], emit)


def inspect_running_total(loop, ret, counter, emit):
    block = field(loop, "body")
    if not block or block.type != "compound_statement":
        return
    # Require an unconditional accumulation, followed by a guarded increment.
    # Skip aliases, shadowing, multiple updates, or other uses in the loop.
    refs = [
        n for n in descendants(loop) if n.type == "identifier" and n.text == ret.text
    ]
    if len(refs) != 3:
        return
    left, test, step = refs
    assignment = left.parent
    if assignment.type != "assignment_expression" or field(assignment, "left") != left:
        return
    op = field(assignment, "operator")
    rhs = field(assignment, "right")
    if not op or op.text != b"+=" or not rhs or rhs.type != "subscript_expression":
        return
    if (
        assignment.parent.parent != block
        or first_expression(assignment.parent) != assignment
    ):
        return
    if step.parent.type != "update_expression" or step.parent.text.replace(
        b" ", b""
    ) not in (ret.text + b"++", b"++" + ret.text):
        return
    if first_expression(step.parent.parent) != step.parent:
        return
    guard = next(
        (
            s
            for s in block.named_children
            if s.type == "if_statement"
            and s.start_byte <= test.start_byte < step.end_byte <= s.end_byte
        ),
        None,
    )
    cond = field(guard, "condition")
    branch = field(guard, "consequence")
    if not cond or not branch or field(guard, "alternative"):
        return
    if test.end_byte > cond.end_byte or step.start_byte < branch.start_byte:
        return
    if step.parent.parent != branch and step.parent.parent.parent != branch:
        return
    if (
        test.parent.type != "binary_expression"
        or not field(test.parent, "operator")
        or field(test.parent, "operator").text != b"=="
    ):
        return
    if b"0" not in [c.text for c in test.parent.named_children]:
        return
    x = ret.text.decode()
    y = counter.text.decode()
    emit(
        "CPP002",
        line(step),
        [(n.start_byte, n.end_byte, y) for n in (step, ret)],
        detail=f"Line {line(left)} accumulates {rhs.text.decode()} into {x}. Incrementing {x} here changes the next zero check even if the next array entry is zero. Line {line(ret)} returns that running total. If the goal is to count how often the branch runs, increment and return {y} instead.",
    )
