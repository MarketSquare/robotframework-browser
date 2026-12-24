from unittest.mock import create_autospec

import pytest
import rellu
from invoke import Context

from tasks import releasing
from tasks.releasing import REPOSITORY, release_notes

GENERATED = """# Browser library 22.0.0

## Most important enhancements

**EXPLAIN** or remove these.

### Käyttäjä sees this (#1)

The word **EXPLAIN** in a comment stays.

## Acknowledgements

**EXPLAIN** or remove these.

### Second (#2)
"""
WITHOUT_EXPLAIN_LINES = """# Browser library 22.0.0

## Most important enhancements

### Käyttäjä sees this (#1)

The word **EXPLAIN** in a comment stays.

## Acknowledgements

### Second (#2)
"""


@pytest.fixture
def generator_class(monkeypatch):
    generator_class = create_autospec(rellu.ReleaseNotesGenerator)
    generator_class.return_value.generate.side_effect = lambda version, *, file, token: (
        file.write(GENERATED)
    )
    monkeypatch.setattr(rellu, "ReleaseNotesGenerator", generator_class)
    return generator_class


def test_release_notes_are_written_to_the_version_file(
    generator_class, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        releasing, "RELEASE_NOTES_PATH", tmp_path / "notes" / "Browser-{version}.md"
    )

    release_notes(Context(), version="22.0.0", token="secret", write=True)

    written = tmp_path / "notes" / "Browser-22.0.0.md"
    assert written.read_text(encoding="utf-8") == WITHOUT_EXPLAIN_LINES
    assert generator_class.call_args.args[0] == REPOSITORY
    generate = generator_class.return_value.generate
    assert generate.call_args.args[0].version == "22.0.0"
    assert generate.call_args.kwargs["token"] == "secret"


def test_release_notes_are_printed_without_write(generator_class, capsys):
    release_notes(Context(), version="22.0.0")

    assert capsys.readouterr().out == WITHOUT_EXPLAIN_LINES


def test_intro_has_no_placeholders_left(generator_class):
    release_notes(Context(), version="22.0.0")

    intro = generator_class.call_args.args[2]
    assert "REPLACE_" not in intro
    assert "**UPDATE**" not in intro
