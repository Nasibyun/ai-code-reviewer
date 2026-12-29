"""Review explicit files or tracked changes. Never run the reviewed source."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

from .engine import analyze, compare
from .rules import EXTENSIONS, RULES, WEIGHTS


def git(*args):
    cmd = ["git", *args]
    try:
        return subprocess.run(cmd, capture_output=True, check=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(
            f"Git {args[0]} failed. Check the repository and base ref."
        ) from exc


def read_source(raw, path):
    if len(raw) > 240000:
        raise ValueError(f"{path} exceeds the file size limit")
    code = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if (
        len(code) > 60000
        or code.count("\n") >= 2500
        or "\0" in code
        or any(len(line) > 3000 for line in code.split("\n"))
    ):
        raise ValueError(f"{path} exceeds review limits or contains binary data")
    return code


def lang(path):
    return EXTENSIONS.get(path.suffix[1:].lower())


def targets(files, base):
    if not base:
        for file in files:
            path = Path(file)
            if not lang(path):
                raise ValueError(f"Unsupported file type: {file}")
            yield path, None
        return
    if (
        Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve()
        != Path.cwd().resolve()
    ):
        raise ValueError("Run --base from the repository root.")
    commit = (
        git("rev-parse", "--verify", "--end-of-options", base + "^{commit}")
        .decode()
        .strip()
    )
    changed = git(
        "diff",
        "--name-only",
        "--no-renames",
        "--diff-filter=AM",
        "-z",
        commit,
        "--",
        *files,
    )
    for name in changed.decode().split("\0"):
        if not name:
            continue
        path = Path(name)
        if not lang(path) or path.is_symlink() or not path.is_file():
            continue
        if not path.resolve().is_relative_to(Path.cwd().resolve()):
            raise ValueError("File outside repository.")
        original = b""
        if git("ls-tree", "-z", commit, "--", ":(literal)" + name):
            original = git("cat-file", "blob", commit + ":" + name)
        yield path, read_source(original, path)


def scan(files, base=None):
    rows = []
    for path, original in targets(files, base):
        if path.stat().st_size > 240000:
            raise ValueError(f"{path} exceeds file size limit.")
        code = read_source(path.read_bytes(), path)
        report = analyze(code, lang(path), str(path))
        issues = report["issues"]
        resolved = 0
        if original is not None:
            prior = analyze(original, lang(path), str(path))
            if prior["truncated"]:
                raise ValueError(f"Too many baseline issues in {path}.")
            issues, resolved = compare(prior["issues"], issues)
        if report["truncated"]:
            raise ValueError(f"Too many issues in {path}. Split this file.")
        rows.append(
            {
                "path": path.as_posix(),
                "score": report["score"],
                "issues": issues,
                "resolved": resolved,
            }
        )
    return rows


def sarif(rows):
    levels = {"high": "error", "medium": "warning", "low": "note"}
    results = []
    for row in rows:
        for issue in row["issues"]:
            results.append(
                {
                    "ruleId": issue["rule"],
                    "level": levels[issue["severity"]],
                    "message": {
                        "text": issue["title"]
                        + ". "
                        + issue["detail"]
                        + " "
                        + issue["advice"]
                    },
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": quote(row["path"])},
                                "region": {"startLine": issue["line"]},
                            }
                        }
                    ],
                }
            )
    rules = [
        {
            "id": k,
            "shortDescription": {"text": v.title},
            "fullDescription": {"text": v.detail},
        }
        for k, v in RULES.items()
        if k != "AI"
    ]
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CodeLens",
                        "semanticVersion": "2.1.0",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*")
    parser.add_argument(
        "--base",
        help="Git ref. Report only new findings in changed tracked files, from the repo root.",
    )
    parser.add_argument("--format", choices=["text", "sarif", "json"], default="text")
    parser.add_argument("--fail-on", choices=["none", *WEIGHTS], default="high")
    args = parser.parse_args(argv)
    if not args.files and not args.base:
        parser.error("Provide filenames or --base REF.")
    try:
        rows = scan(args.files, args.base)
    except (OSError, ValueError) as exc:
        print(f"CodeLens: {exc}", file=sys.stderr)
        return 2
    if args.format == "text":
        for row in rows:
            score = (
                "Invalid syntax" if row["score"] is None else str(row["score"]) + "/100"
            )
            print(
                f"{row['path']} · {score} · {len(row['issues'])} {'new ' if args.base else ''}findings · {row['resolved']} resolved"
            )
            for issue in row["issues"]:
                print(
                    f"  L{issue['line']} {issue['severity']} {issue['rule']} {issue['title']}"
                )
        if not rows:
            print("No supported changes.")
    else:
        print(json.dumps(rows if args.format == "json" else sarif(rows), indent=2))
    threshold = WEIGHTS.get(args.fail_on, 999)
    return int(
        any(WEIGHTS[i["severity"]] >= threshold for row in rows for i in row["issues"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
