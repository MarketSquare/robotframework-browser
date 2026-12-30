from unittest.mock import MagicMock, patch

import pytest

from Browser.browser import Browser
from Browser.utils import AutoClosingLevel


def _attrs(scope_id: str = "s1") -> dict:
    return {"id": scope_id, "status": "PASS"}


@pytest.fixture
def suite_auto_close_browser() -> Browser:
    return Browser(
        enable_presenter_mode=True, auto_closing_level=AutoClosingLevel.SUITE
    )


def _stub_end_suite(lib: Browser) -> None:
    lib._remove_from_scope_stack = MagicMock()
    lib.suite_ids = {"s1": None}
    lib._rf_context = MagicMock()
    lib._rf_context.context.return_value = {}
    lib._playwright_state = MagicMock()
    lib.execute_auto_closing = MagicMock()


def test_end_suite_waits_with_presenter_mode_before_suite_auto_close(
    suite_auto_close_browser: Browser,
) -> None:
    lib = suite_auto_close_browser
    _stub_end_suite(lib)
    with patch("Browser.browser.time.sleep") as sleep:
        lib._end_suite("Example", _attrs())
    sleep.assert_called_once_with(5.0)
    lib.execute_auto_closing.assert_called_once()


def test_end_suite_does_not_wait_without_presenter_mode() -> None:
    lib = Browser(auto_closing_level=AutoClosingLevel.SUITE)
    _stub_end_suite(lib)
    with patch("Browser.browser.time.sleep") as sleep:
        lib._end_suite("Example", _attrs())
    sleep.assert_not_called()


def test_end_suite_does_not_wait_when_auto_closing_level_is_test() -> None:
    lib = Browser(enable_presenter_mode=True, auto_closing_level=AutoClosingLevel.TEST)
    _stub_end_suite(lib)
    with patch("Browser.browser.time.sleep") as sleep:
        lib._end_suite("Example", _attrs())
    sleep.assert_not_called()


def test_end_test_still_waits_with_presenter_mode_at_test_auto_close() -> None:
    lib = Browser(enable_presenter_mode=True, auto_closing_level=AutoClosingLevel.TEST)
    lib._remove_from_scope_stack = MagicMock()
    lib.current_test_id = "t1"
    lib.is_test_case_running = True
    lib._rf_context = MagicMock()
    lib._rf_context.context.return_value = {}
    lib._playwright_state = MagicMock()
    lib._unresolved_promises = []
    lib.execute_auto_closing = MagicMock()
    with patch("Browser.browser.time.sleep") as sleep:
        lib._end_test("Example", _attrs("s1-t1"))
    sleep.assert_called_once_with(5.0)
