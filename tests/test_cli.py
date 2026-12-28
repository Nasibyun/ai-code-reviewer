import json

from src.cli import git, main, scan


def test_git_diff(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "-q")
    f = tmp_path / "check.py"
    f.write_text("x=1/0\n")
    git("add", "check.py")
    git(
        "-c",
        "user.email=ci@example.com",
        "-c",
        "user.name=CI",
        "commit",
        "-qm",
        "test baseline",
    )
    f.write_text("\nx=1/0\n")
    assert main(["--base", "HEAD"]) == 0
    f.write_text("y=2/0\n")
    row = scan([], "HEAD")[0]
    assert len(row["issues"]) == row["resolved"] == 1
    assert main(["--base", "HEAD"]) == 1
    assert main(["--base", "missing"]) == 2


def test_sarif(tmp_path, capsys):
    f = tmp_path / "hello world.js"
    f.write_text("debugger;")
    assert main([str(f), "--format", "sarif", "--fail-on", "low"]) == 1
    item = json.loads(capsys.readouterr().out)["runs"][0]["results"][0]
    assert item["ruleId"] == "JS001"
    assert (
        "hello%20world.js"
        in item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    )
