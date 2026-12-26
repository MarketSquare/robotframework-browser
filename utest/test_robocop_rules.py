import subprocess
import sys
from pathlib import Path

import pytest

RULE = Path(__file__).parents[1] / "tools" / "robocop_rules" / "no_documentation.py"


def run_rule(tmp_path: Path, section: str, *body: str) -> subprocess.CompletedProcess:
    suite = tmp_path / "suite.robot"
    lines = [f"*** {section} ***", "Example", *(f"    {line}" for line in body)]
    suite.write_text("\n".join([*lines, "    No Operation", ""]), encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "robocop",
            "check",
            "--no-cache",
            "--custom-rules",
            str(RULE),
            "--select",
            "no-documentation",
            str(suite),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("section", "body"),
    [
        ("Test Cases", ["[Documentation]    Opens a page."]),
        ("Test Cases", ["[Documentation]    LOGIN works."]),
        ("Test Cases", ["[Documentation]    Why.", "...", "...    SKIP Blocked"]),
        ("Test Cases", ["[Documentation]    LOG 1:1    INFO    One", "...    two"]),
        ("Keywords", ["[Documentation]    Opens a page."]),
        ("Keywords", ["[Documentation]    LOG 1:1    INFO    One"]),
    ],
)
def test_documentation_is_reported(tmp_path, section, body):
    result = run_rule(tmp_path, section, *body)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "BRO01" in result.stdout


@pytest.mark.parametrize(
    ("section", "body"),
    [
        ("Test Cases", []),
        ("Test Cases", ["# WebKit differs here"]),
        ("Test Cases", ["[Documentation]    LOG 1:1    INFO    One"]),
        ("Test Cases", ["[Documentation]    FAIL Boom"]),
        ("Test Cases", ["[Documentation]    SKIP Blocked"]),
        ("Test Cases", ["[Documentation]    PASS Done"]),
        (
            "Test Cases",
            ["[Documentation]    ...", "...    FAIL Boom", "...    LOG 1:1    NONE"],
        ),
        ("Keywords", []),
        (
            "Keywords",
            ["# robocop: off=no-documentation", "[Documentation]    Long reason."],
        ),
    ],
)
def test_documentation_is_accepted(tmp_path, section, body):
    result = run_rule(tmp_path, section, *body)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "No issues found" in result.stdout
