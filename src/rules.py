"""One catalog shared by the browser, CLI, and analysis engine."""

from dataclasses import dataclass

LANGUAGES = {
    "python": ("Python", "py pyw"),
    "javascript": ("JavaScript", "js jsx mjs cjs"),
    "typescript": ("TypeScript", "ts tsx"),
    "cpp": ("C++", "cpp cc cxx hpp hh"),
    "c": ("C", "c h"),
    "java": ("Java", "java"),
    "go": ("Go", "go"),
    "rust": ("Rust", "rs"),
    "csharp": ("C#", "cs"),
    "php": ("PHP", "php"),
    "kotlin": ("Kotlin", "kt kts"),
    "swift": ("Swift", "swift"),
}
EXTENSIONS = {e: k for k, (_, exts) in LANGUAGES.items() for e in exts.split()}


@dataclass(frozen=True)
class Rule:
    severity: str
    category: str
    title: str
    detail: str
    advice: str


RULES = {
    "CPP001": Rule(
        "medium",
        "Data flow",
        "Unused local variable",
        "An initialized scalar has no references in this function.",
        "Check the counter and return value before removing the declaration.",
    ),
    "CPP002": Rule(
        "high",
        "Logic",
        "Running total used as a counter",
        "An extra increment changes subsequent prefix values and the final result.",
        "Keep the running total and event count separate. Verify the intended output before applying both changes.",
    ),
    "SYN001": Rule(
        "high",
        "Syntax",
        "Invalid syntax",
        "The parser could not read this section. Other findings may be incomplete.",
        "Check the indicated line and the preceding expression.",
    ),
    "PY001": Rule(
        "high",
        "Correctness",
        "Mutable default argument",
        "Python creates this default once. Mutating it can leak data between calls.",
        "Use None as the default and create a fresh value inside the function.",
    ),
    "PY002": Rule(
        "medium",
        "Reliability",
        "Bare except clause",
        "A bare except can swallow keyboard interrupts and shutdown signals.",
        "Catch the specific errors this block can handle.",
    ),
    "PY003": Rule(
        "low",
        "Style",
        "Equality check against None",
        "Equality can call a custom __eq__ method. An identity check tests for None directly.",
        "Use is None or is not None.",
    ),
    "PY004": Rule(
        "medium",
        "Performance",
        "Unnecessary list allocation",
        "This reduction builds an entire temporary list before it starts processing elements.",
        "Use a generator expression to consume one item at a time.",
    ),
    "PY005": Rule(
        "high",
        "Correctness",
        "Duplicate dictionary key",
        "The later entry replaces an earlier value with the same key.",
        "Remove the duplicate or give the values separate keys.",
    ),
    "PY006": Rule(
        "medium",
        "Reliability",
        "Blocking sleep in async code",
        "time.sleep pauses the thread that runs the event loop.",
        "Use await asyncio.sleep inside a coroutine.",
    ),
    "PY007": Rule(
        "medium",
        "Correctness",
        "Assert always passes",
        "A nonempty tuple is always truthy, so the assertion never fails.",
        "Use assert condition, message without wrapping both in a tuple.",
    ),
    "PY008": Rule(
        "medium",
        "Performance",
        "Linear search inside a loop",
        "Repeated membership tests on a list can rescan the full collection on every iteration.",
        "Consider a set for membership checks if the values are hashable.",
    ),
    "PY009": Rule(
        "low",
        "Readability",
        "Unused import",
        "This imported name has no references in this file.",
        "Remove it unless it is meant for re-export or has import side effects.",
    ),
    "GEN001": Rule(
        "high",
        "Correctness",
        "Division by zero",
        "This operation uses a literal zero divisor. Depending on the language it may fail or produce a non-finite result.",
        "Check how the divisor is computed and handle zero explicitly.",
    ),
    "GEN002": Rule(
        "medium",
        "Control flow",
        "Unreachable statement",
        "A preceding statement exits this block before control can reach this line.",
        "Remove this code or move it before the exit.",
    ),
    "GEN003": Rule(
        "medium",
        "Reliability",
        "Empty catch block",
        "This handler discards failures without reporting or recovering from them.",
        "Handle the expected exception or propagate it.",
    ),
    "GEN004": Rule(
        "high",
        "Correctness",
        "Assignment in condition",
        "This condition overwrites a value and tests the result.",
        "Check whether you intended a comparison.",
    ),
    "GEN005": Rule(
        "medium",
        "Correctness",
        "Loose equality comparison",
        "Implicit conversion can make values with different types compare equal.",
        "Use strict equality when the types should match.",
    ),
    "GEN006": Rule(
        "medium",
        "Correctness",
        "Self-comparison",
        "The same name appears on both sides. This often means one operand is wrong.",
        "Verify both operands. A NaN check may be intentional.",
    ),
    "GEN007": Rule(
        "medium",
        "Maintainability",
        "Deeply nested logic",
        "Four levels of branching or looping make this path difficult to follow.",
        "Consider guard clauses or extract an inner operation.",
    ),
    "GEN008": Rule(
        "low",
        "Maintainability",
        "Long function",
        "This function spans more than 60 lines.",
        "Look for cohesive steps to extract into named helpers.",
    ),
    "JS001": Rule(
        "low",
        "Cleanup",
        "Debugger statement",
        "This can interrupt execution when developer tools are open.",
        "Remove it before shipping.",
    ),
    "JS002": Rule(
        "low",
        "Readability",
        "Function-scoped variable",
        "var declarations are hoisted and can outlive the block where they appear.",
        "Prefer const or let after checking scope and reassignment.",
    ),
    "RS001": Rule(
        "medium",
        "Reliability",
        "Unchecked unwrap",
        "An unexpected None or Err may cause a panic.",
        "Handle the failure or propagate it with the question mark operator.",
    ),
    "NULL001": Rule(
        "medium",
        "Reliability",
        "Forced unwrap",
        "Forcing an absent value can cause a runtime failure.",
        "Use optional binding or handle the missing value explicitly.",
    ),
    "AI": Rule(
        "medium",
        "Gemini",
        "Model suggestion",
        "An optional model review with a matching source line.",
        "Review the suggested change and run your tests.",
    ),
}
WEIGHTS = {"high": 10, "medium": 5, "low": 2}
