"""The CI failure page as its reader sees it: opened in a real browser."""

import json
from pathlib import Path

import pytest

import Browser
from Browser.utils.data_types import SelectAttribute
from tools.ci_failures.render_html import write as write_page
from tools.ci_failures.report import build
from utest.test_tool_ci_failures import seed

LOGIN = "Test.Login.Login Works"
UPLOAD = "Test.Files.Upload Works"
RARE = "Test.Files.Rare"

FIXED = "Deadline exceeded"
OPEN = "Element not found"
CAME_BACK = "Port in use"


def _failure(test: str, signature: str, sha: str, **extra) -> dict:
    return {
        "test": test,
        "status": "FAIL",
        "signature": signature,
        "sha": sha,
        "logs": [("FAIL", "Click", f"{signature} in {sha}")],
        **extra,
    }


#: `seed` dates the Runs from 2026-08-20, one day apart in order of first use.
RESULTS = [
    # Only here so that the archive ends well after the failures do.
    *({"test": LOGIN, "status": "PASS", "sha": f"sha{n}"} for n in range(1, 11)),
    _failure(LOGIN, OPEN, "sha1", platform="win32"),
    _failure(LOGIN, OPEN, "sha2", platform="win32"),
    _failure(LOGIN, FIXED, "sha3", platform="darwin"),
    _failure(UPLOAD, CAME_BACK, "sha9", platform="linux"),
    _failure(UPLOAD, CAME_BACK, "sha10", platform="linux"),
    _failure(RARE, "<b>odd</b> & rare", "sha1"),
    _failure(
        "Test.Db.Reads",
        "No database",
        "sha2",
        suite="Test.Db",
        scope="suite_setup",
        owner="Test.Db",
    ),
]
KNOWN = [
    {"test": LOGIN, "signature": FIXED, "cause": "A slow timer", "fixed_by": "abc"},
    {
        "test": UPLOAD,
        "signature": CAME_BACK,
        "cause": "A leaked server",
        "fixed_by": "def",
        "fix_verified": "2026-08-25",
    },
]


@pytest.fixture(scope="module")
def page_url(tmp_path_factory) -> str:
    home: Path = tmp_path_factory.mktemp("page")
    db, known = home / "ci.sqlite3", home / "known.json"
    seed(db, RESULTS)
    known.write_text(json.dumps(KNOWN), encoding="utf-8")
    return write_page(build(db, known_causes=known), home / "report.html").as_uri()


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    Browser.Browser._output_dir = str(tmp_path_factory.mktemp("browser"))
    library = Browser.Browser(timeout="5s")
    library.new_browser(headless=True)
    yield library
    library.close_browser("ALL")


@pytest.fixture
def page(browser, page_url):
    browser.new_page(page_url, wait_until="domcontentloaded")
    yield browser
    browser.close_page()


def _texts(page, selector: str) -> list[str]:
    return page.evaluate_javascript(
        None,
        f"() => [...document.querySelectorAll({json.dumps(selector)})]"
        ".filter(e => e.checkVisibility()).map(e => e.innerText.trim())",
    )


def _listed(page) -> list[tuple[str, str]]:
    return list(zip(_texts(page, ".item .name"), _texts(page, ".item .n"), strict=True))


def _choose(page, name: str, value: str) -> None:
    page.select_options_by(f"select[name={name}]", SelectAttribute.value, value)


def _open(page, name: str) -> None:
    page.click(f".item:has-text('{name}')")


def test_it_opens_on_what_is_not_resolved_one_row_per_test(page):
    assert _listed(page) == [
        ("Upload Works", "2"),
        ("Login Works", "2"),
        ("Db", "1"),
        ("Rare", "1"),
    ]
    assert _texts(page, ".summary") == ["4 of 4 tests and suites, 6 failures"]


def test_any_status_adds_the_errors_whose_fix_is_merged(page):
    _choose(page, "status", "")

    assert ("Login Works", "3") in _listed(page)
    _open(page, "Login Works")
    assert _texts(page, ".error-row .signature") == [OPEN, FIXED]


def test_a_merged_fix_is_listed_under_its_own_status(page):
    _choose(page, "status", "fixed")

    assert _listed(page) == [("Login Works", "1")]
    assert "A slow timer" in _texts(page, ".about")[0]


def test_a_verified_error_that_failed_again_is_not_resolved(page):
    _open(page, "Upload Works")

    assert _texts(page, ".error-row .chip") == ["came back"]


def test_platform_counts_are_of_the_errors_shown(page):
    """The configuration rates count every error the test ever failed with."""
    _open(page, "Login Works")

    assert _texts(page, ".platform") == [
        "win32\n2 of 2",
        "darwin\n0 of 1",
        "linux\n0 of 10",
    ]
    assert _texts(page, ".magnitude")[0].split("\n")[:2] == ["2 / 13", "15.4% of runs"]


def test_picking_an_error_narrows_the_failures_and_picking_it_again_restores_them(page):
    _choose(page, "status", "")
    _open(page, "Login Works")
    assert len(_texts(page, ".failure-row")) == 3

    page.click(f".error-row:has-text('{FIXED}')")
    assert len(_texts(page, ".failure-row")) == 1
    assert "Deadline exceeded in sha3" in _texts(page, ".evidence")[0]

    page.click(f".error-row:has-text('{FIXED}')")
    assert len(_texts(page, ".failure-row")) == 3


def test_one_log_is_shown_at_a_time(page):
    _open(page, "Login Works")
    (newest,) = _texts(page, ".evidence")
    assert "Element not found in sha2" in newest

    page.click(".failure-row:visible >> nth=1")
    (older,) = _texts(page, ".evidence")
    assert "Element not found in sha1" in older


def test_filters_choose_rows_by_platform_age_and_repetition(page):
    _choose(page, "platform", "win32")
    assert _listed(page) == [("Login Works", "2")]

    _choose(page, "platform", "")
    _choose(page, "days", "7")
    assert _listed(page) == [("Upload Works", "2")]

    _choose(page, "days", "")
    page.check_checkbox("input[name=repeated]")
    assert _listed(page) == [("Upload Works", "2"), ("Login Works", "2")]


def test_search_reads_names_and_errors_and_says_when_nothing_matches(page):
    page.fill_text("input[name=search]", "ELEMENT NOT")
    assert _listed(page) == [("Login Works", "2")]
    assert _texts(page, ".detail .title") == [LOGIN]

    page.fill_text("input[name=search]", "no such thing")
    assert _listed(page) == []
    assert _texts(page, ".nothing") == ["Nothing matches these filters."]


def test_latest_first_sorts_by_the_last_failure(page):
    _choose(page, "sort", "last")

    assert [name for name, _ in _listed(page)] == [
        "Upload Works",
        "Login Works",
        "Db",
        "Rare",
    ]


def test_a_broken_fixture_is_listed_with_the_tests_and_counts_suite_runs(page):
    _open(page, "Db")

    assert _texts(page, ".detail .scope") == ["SUITE SETUP"]
    assert "of suite runs" in _texts(page, ".magnitude")[0]
    assert "Test.Db.Reads" in _texts(page, ".about")[0]


def test_what_ci_reported_is_text_and_never_markup(page):
    _open(page, "Rare")

    assert _texts(page, ".error-row .signature") == ["<b>odd</b> & rare"]


def test_the_statistics_open_on_a_click(page):
    assert _texts(page, ".tiles") == []
    assert "10 runs" in _texts(page, ".stats > summary")[0]

    page.click(".stats > summary")
    assert len(_texts(page, ".tiles")) == 1


def test_a_failure_is_picked_from_the_keyboard(page):
    _open(page, "Login Works")
    page.focus(".failure-row:visible >> nth=1")
    page.keyboard_key("press", "Enter")

    assert "Element not found in sha1" in _texts(page, ".evidence")[0]
