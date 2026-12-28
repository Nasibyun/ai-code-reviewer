"""Python checks use AST byte offsets so Unicode identifiers preserve edit ranges."""

import ast


def inspect_python(code, emit):
    lines = code.encode().split(b"\n")
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)

    def start(n):
        return offsets[n.lineno - 1] + n.col_offset

    def end(n):
        return offsets[n.end_lineno - 1] + n.end_col_offset

    def part(n):
        return raw[start(n) : end(n)].decode()

    raw = code.encode()
    try:
        root = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError) as exc:
        emit(
            "SYN001",
            getattr(exc, "lineno", None) or 1,
            detail=getattr(exc, "msg", "Unable to parse Python."),
        )
        return
    nodes = list(ast.walk(root))
    names = {n.id for n in nodes if isinstance(n, ast.Name)}
    parents = {child: n for n in nodes for child in ast.iter_child_nodes(n)}

    def ancestors(n):
        while n in parents:
            n = parents[n]
            yield n
            if isinstance(
                n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
            ):
                break

    def defaults(n):
        args = n.args
        pos = args.posonlyargs + args.args
        pairs = list(zip(pos[len(pos) - len(args.defaults) :], args.defaults)) + list(
            zip(args.kwonlyargs, args.kw_defaults)
        )
        for param, d in pairs:
            if not isinstance(d, (ast.List, ast.Dict, ast.Set)):
                continue
            edits = []
            first = n.body[0]
            indent = lines[first.lineno - 1][: first.col_offset].decode()
            doc = (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            )
            if (
                not indent.strip()
                and not doc
                and d.lineno == d.end_lineno
                and not (d.keys if isinstance(d, ast.Dict) else d.elts)
                and not param.annotation
            ):
                name = param.arg
                edits = [
                    (start(d), end(d), "None"),
                    (
                        start(first),
                        start(first),
                        f"if {name} is None:\n{indent}"
                        + ("\t" if "\t" in indent else "    ")
                        + f"{name} = {part(d)}\n{indent}",
                    ),
                ]
            emit(
                "PY001",
                d.lineno,
                edits,
                detail=f"The default for “{param.arg}” is shared across calls. Changes from one call can affect the next.",
            )

    def comparison(n):
        a, b = n.left, n.comparators[0]
        if isinstance(n.ops[0], (ast.Eq, ast.NotEq)) and any(
            isinstance(v, ast.Constant) and v.value is None for v in [a, b]
        ):
            edits = []
            if raw[end(a) : start(b)].strip() in (b"==", b"!="):
                op = " is " if isinstance(n.ops[0], ast.Eq) else " is not "
                edits = [(end(a), start(b), op)]
            emit("PY003", n.lineno, edits)
        if (
            isinstance(n.ops[0], (ast.In, ast.NotIn))
            and isinstance(b, ast.List)
            and len(b.elts) > 4
            and any(isinstance(x, (ast.For, ast.While)) for x in ancestors(n))
        ):
            emit("PY008", n.lineno)

    def call(n):
        if (
            isinstance(n.func, ast.Name)
            and n.func.id in ("sum", "min", "max")
            and len(n.args) == 1
            and not n.keywords
            and isinstance(n.args[0], ast.ListComp)
        ):
            arg = n.args[0]
            if not any(
                isinstance(x, ast.Await)
                or isinstance(x, ast.comprehension)
                and x.is_async
                for x in ast.walk(arg)
            ):
                emit(
                    "PY004",
                    arg.lineno,
                    [(start(arg), start(arg) + 1, ""), (end(arg) - 1, end(arg), "")],
                )
        elif (
            isinstance(n.func, ast.Attribute)
            and n.func.attr == "sleep"
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "time"
            and any(isinstance(x, ast.AsyncFunctionDef) for x in ancestors(n))
        ):
            emit("PY006", n.lineno)

    def dictionary(n):
        seen = set()
        for k in n.keys:
            if isinstance(k, ast.Constant):
                if k.value in seen:
                    emit("PY005", k.lineno)
                seen.add(k.value)

    for n in nodes:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defaults(n)
        elif isinstance(n, ast.ExceptHandler) and n.type is None:
            emit("PY002", n.lineno)
        elif isinstance(n, ast.Compare) and len(n.ops) == 1:
            comparison(n)
        elif isinstance(n, ast.Call):
            call(n)
        elif isinstance(n, ast.Dict):
            dictionary(n)
        elif (
            isinstance(n, ast.Assert) and isinstance(n.test, ast.Tuple) and n.test.elts
        ):
            emit("PY007", n.lineno)
        elif (
            isinstance(n, (ast.Import, ast.ImportFrom))
            and getattr(n, "module", None) != "__future__"
            and isinstance(parents.get(n), ast.Module)
        ):
            for alias in n.names:
                name = alias.asname or alias.name.split(".")[0]
                if (
                    name != "*"
                    and name not in names
                    and alias.asname != alias.name
                    and "__all__" not in names
                ):
                    emit(
                        "PY009",
                        alias.lineno,
                        detail=f"No reference to “{name}” was found in this file. Check for re-exports or import side effects.",
                    )
