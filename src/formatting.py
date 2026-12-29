"""Format code as data. Never invoke a compiler or run the submitted program."""

import os
import subprocess
from importlib.util import find_spec
from pathlib import Path

from .engine import parse, syntax_ok

EXTENSIONS = {"cpp": "cpp", "c": "c", "java": "java"}
STYLE = (
    "{BasedOnStyle: LLVM, IndentWidth: 4, AccessModifierOffset: -4, "
    "ColumnLimit: 84, SortIncludes: Never, ReflowComments: false, "
    "AllowShortFunctionsOnASingleLine: None, AllowShortBlocksOnASingleLine: Never, "
    "AllowShortIfStatementsOnASingleLine: Never, "
    "AllowShortLoopsOnASingleLine: false, BreakStringLiterals: false, "
    "FixNamespaceComments: false, PointerAlignment: Left}"
)


class FormatError(ValueError):
    pass


def _tokens(code, lang):
    root = parse(code, lang)
    if root.has_error:
        raise FormatError("Fix syntax errors before formatting this file.")
    # Compare leaves including punctuation and literals, or whole preprocessor
    # directives. Newlines can change a macro's meaning.
    work = [root]
    while work:
        node = work.pop()
        if not node.child_count or node.type in {
            "preproc_def",
            "preproc_function_def",
            "preproc_call",
            "comment",
            "string_literal",
            "raw_string_literal",
            "char_literal",
        }:
            if node.text.strip():
                yield node.type, node.text
        else:
            work.extend(reversed(node.children))


def fits_editor(code):
    return (
        len(code) <= 60000
        and "\x00" not in code
        and code.count("\n") < 2500
        and all(len(line) <= 3000 for line in code.split("\n"))
    )


def format_code(code, lang):
    if lang not in EXTENSIONS:
        raise FormatError("Formatting is available for C, C++ and Java.")
    package = find_spec("clang_format")
    if not package or not package.origin:
        raise FormatError("Install the project requirements to enable formatting.")
    binary = (
        Path(package.origin).parent
        / "data"
        / "bin"
        / ("clang-format.exe" if os.name == "nt" else "clang-format")
    )
    try:
        result = subprocess.run(
            [
                str(binary),
                "--style=" + STYLE,
                "--assume-filename=source." + EXTENSIONS[lang],
            ],
            input=code.encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise FormatError(
            "The formatter is unavailable. Your source is unchanged."
        ) from exc
    formatted = result.stdout.decode().replace("\r\n", "\n").rstrip("\n")
    if not fits_editor(formatted) or not formatted.strip():
        raise FormatError("The formatted file exceeds the editor limits.")
    if list(_tokens(code, lang)) != list(_tokens(formatted, lang)):
        raise FormatError(
            "Formatting would change source tokens. Your source is unchanged."
        )
    return formatted


def prepare_solution(code, lang):
    candidate = code.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if (
        not candidate.strip()
        or candidate.lstrip().startswith("```")
        or "\x00" in candidate
    ):
        raise ValueError("Expected source code")
    if lang in EXTENSIONS:
        try:
            candidate = format_code(candidate, lang)
        except FormatError:
            # A missing binary must not turn a compact response into a broken preview.
            if len(candidate.splitlines()) < 3 or any(
                len(line) > 120 for line in candidate.splitlines()
            ):
                raise
    if not fits_editor(candidate) or not syntax_ok(candidate, lang):
        raise ValueError("Invalid solution")
    if any(
        len(line) > 500 or (len(line) > 120 and line.count(";") >= 4)
        for line in candidate.splitlines()
    ):
        raise ValueError("Please return readable lines")
    return candidate


def cpp_entries(code):
    """Identify callable names and arities, including methods on the outer class."""
    found = set()
    work = [(parse(code, "cpp"), "")]
    while work:
        node, scope = work.pop()
        if node.type in {"class_specifier", "struct_specifier"}:
            name = node.child_by_field_name("name")
            if name:
                scope = name.text
        if node.type == "function_definition":
            decl = node.child_by_field_name("declarator")
            while decl and decl.type != "function_declarator":
                decl = decl.child_by_field_name("declarator")
            if decl:
                name = decl.child_by_field_name("declarator")
                params = decl.child_by_field_name("parameters")
                if name and params:
                    found.add(
                        (
                            scope,
                            name.text,
                            sum(
                                p.type.endswith("parameter_declaration")
                                for p in params.named_children
                            ),
                        )
                    )
            continue
        work.extend((child, scope) for child in node.named_children)
    return found
