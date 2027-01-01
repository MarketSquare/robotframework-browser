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
STALLED = "Test.Login.Stalls"
UPLOAD = "Test.Files.Upload Works"
RARE = "Test.Files.Saves Log.html File"

FIXED = "Deadline exceeded"
OPEN = "Element not found"
CAME_BACK = "Port in use"


def _failure(test: str, signature: str, sha: str, **extra) -> dict:
    suite = extra.get("owner") or ".".join(test.split(".")[:2])
    return {
        "test": test,
        "suite": suite,
        "name": test.removeprefix(f"{suite}."),
        "status": "FAIL",
        "signature": signature,
        "message": signature,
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
    _failure(STALLED, "Stalled", "sha1"),
    _failure(UPLOAD, CAME_BACK, "sha9", platform="linux"),
    _failure(UPLOAD, CAME_BACK, "sha10", platform="linux"),
    _failure(RARE, "<b>odd</b> & rare", "sha1"),
    _failure(
        "Test.Db 1.Db 1.1.Reads",
        "No database",
        "sha2",
        scope="suite_setup",
        owner="Test.Db 1.Db 1.1",
    ),
]
KNOWN = [
    {"test": LOGIN, "signature": FIXED, "cause": "A slow timer", "fixed_by": "abc"},
    {"test": STALLED, "signature": "Stalled", "fixed_by": "fed"},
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
        ("Db 1.1", "1"),
        ("Saves Log.html File", "1"),
    ]
    assert _texts(page, ".summary") == ["4 of 4 tests and suites, 6 failures"]


def test_any_status_adds_the_errors_whose_fix_is_merged(page):
    _choose(page, "status", "")

    assert ("Login Works", "3") in _listed(page)
    _open(page, "Login Works")
    assert _texts(page, ".error-row .signature") == [OPEN, FIXED]


def test_a_merged_fix_is_listed_under_its_own_status(page):
    _choose(page, "status", "fixed")

    assert _listed(page) == [("Login Works", "1"), ("Stalls", "1")]
    assert "A slow timer" in _texts(page, ".error-detail")[0]


def test_a_verified_error_that_failed_again_is_not_resolved(page):
    _open(page, "Upload Works")

    assert _texts(page, ".error-row .chip") == ["failed since"]


def test_platform_counts_are_of_the_errors_shown(page):
    _open(page, "Login Works")

    assert _texts(page, ".platform") == [
        "win32\n2 of 2",
        "darwin\n0 of 1",
        "linux\n0 of 10",
    ]
    assert _texts(page, ".magnitude")[0].split("\n")[:2] == ["2 / 13", "15.4% of runs"]


@pytest.fixture
def on_darwin(page):
    _choose(page, "status", "")
    _choose(page, "platform", "darwin")
    return page


def test_a_platform_narrows_the_list(on_darwin):
    assert _listed(on_darwin) == [("Login Works", "1")]
    assert _texts(on_darwin, ".summary") == ["1 of 5 tests and suites, 1 failure"]


def test_a_platform_narrows_the_errors_and_failures(on_darwin):
    assert _texts(on_darwin, ".error-row .signature") == [FIXED]
    assert len(_texts(on_darwin, ".failure-row")) == 1


def test_a_platform_is_the_denominator_while_the_bars_compare_them_all(on_darwin):
    assert _texts(on_darwin, ".magnitude")[0].split("\n") == [
        "1 / 1",
        "100.0% of runs on darwin",
    ]
    assert _texts(on_darwin, ".platform") == [
        "win32\n2 of 2",
        "darwin\n1 of 1",
        "linux\n0 of 10",
    ]


def test_counts_a_platform_does_not_narrow_say_so(on_darwin):
    assert _texts(on_darwin, ".every-platform") == [
        "The counts below are of every platform."
    ]
    assert _texts(on_darwin, ".once") == ["Hide one-time failures on darwin"]

    _choose(on_darwin, "platform", "")
    on_darwin.click(f".error-row:has-text('{FIXED}')")
    assert _texts(on_darwin, ".every-platform") == []
    assert _texts(on_darwin, ".once") == ["Hide one-time failures"]


def test_a_picked_error_can_be_let_go_when_a_filter_leaves_only_it(page):
    _choose(page, "status", "")
    _open(page, "Login Works")
    page.click(f".error-row:has-text('{FIXED}')")
    _choose(page, "platform", "darwin")
    assert _texts(page, ".tally-of-failures") == ["1 failure of the selected error"]

    page.click(f".error-row:has-text('{FIXED}')")
    assert _texts(page, ".tally-of-failures") == ["1 failure"]


def test_a_fix_recorded_without_a_cause_is_still_named(page):
    _choose(page, "status", "fixed")
    _open(page, "Stalls")

    assert "fixed by fed" in _texts(page, ".cause")[0]


def test_filters_apply_to_the_same_failures(page):
    _choose(page, "status", "")
    _choose(page, "platform", "darwin")
    page.check_checkbox("input[name=repeated]")

    assert _listed(page) == []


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
    _choose(page, "status", "")
    assert [name for name, _ in _listed(page)][:2] == ["Login Works", "Upload Works"]

    _choose(page, "sort", "last")
    assert [name for name, _ in _listed(page)][:2] == ["Upload Works", "Login Works"]


def test_a_broken_fixture_is_listed_with_the_tests_and_counts_suite_runs(page):
    _open(page, "Db")

    assert _texts(page, ".detail .scope") == ["SUITE SETUP"]
    assert "of suite runs" in _texts(page, ".magnitude")[0]
    assert "Reads" in _texts(page, ".error-detail")[0]


def test_what_ci_reported_is_text_and_never_markup(page):
    _open(page, "Saves Log.html File")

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
