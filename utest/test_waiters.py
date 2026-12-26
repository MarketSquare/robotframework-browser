import json
from datetime import timedelta
from unittest.mock import MagicMock

import pytest

from Browser import Browser, ElementState
from Browser.generated.playwright_pb2 import Request, Response


def browser_with(stub: MagicMock, stub_grpc_channel, **library_args) -> Browser:
    browser = Browser(**library_args)
    stub_grpc_channel(browser, stub)
    return browser


def test_wait_for_state_sends_selector_state_and_strict_mode(stub_grpc_channel):
    stub = MagicMock()
    stub.WaitForElementsState.return_value = Response.Empty(log="log message")
    browser = browser_with(stub, stub_grpc_channel)
    browser.wait_for_elements_state("id=myText")
    stub.WaitForElementsState.assert_called_once_with(
        Request.ElementSelectorWithOptions(
            selector="id=myText", options=json.dumps({"state": "visible"}), strict=True
        )
    )


def test_wait_for_state_retries_after_an_error(stub_grpc_channel):
    stub = MagicMock()
    stub.WaitForElementsState.side_effect = [
        AssertionError("not yet"),
        Response.Empty(log="log message"),
    ]
    browser = browser_with(stub, stub_grpc_channel)
    browser.wait_for_elements_state("id=myText")
    assert stub.WaitForElementsState.call_count == 2


def test_wait_for_checked_state_retries_the_checked_function(stub_grpc_channel):
    stub = MagicMock()
    stub.WaitForFunction.side_effect = [
        AssertionError("not yet"),
        Response.Json(log="log message", json="true"),
    ]
    browser = browser_with(stub, stub_grpc_channel)
    browser.wait_for_elements_state("id=myText", ElementState.checked)
    assert stub.WaitForFunction.call_count == 2
    assert stub.WaitForFunction.call_args.args[0] == Request.WaitForFunctionOptions(
        script="e => e.checked", selector="id=myText", options="{}", strict=True
    )


def test_wait_for_state_sends_strict_mode_off(stub_grpc_channel):
    stub = MagicMock()
    stub.WaitForElementsState.return_value = Response.Empty(log="log message")
    browser = browser_with(stub, stub_grpc_channel, strict=False)
    browser.wait_for_elements_state("id=myText")
    assert stub.WaitForElementsState.call_args.args[0].strict is False


def test_wait_for_checked_state_sends_strict_mode_off(stub_grpc_channel):
    stub = MagicMock()
    stub.WaitForFunction.return_value = Response.Json(log="log message", json="true")
    browser = browser_with(stub, stub_grpc_channel, strict=False)
    browser.wait_for_elements_state("id=myText", ElementState.checked)
    assert stub.WaitForFunction.call_args.args[0].strict is False


def timeout_sent_to_node(
    stub_grpc_channel,
    browser_timeout: timedelta,
    state: ElementState,
    timeout: timedelta | None,
) -> float | None:
    browser = Browser(timeout=browser_timeout)
    stub = MagicMock()
    stub_grpc_channel(browser, stub)
    browser.wait_for_elements_state("id=victim", state, timeout)
    options = json.loads(stub.WaitForElementsState.call_args.args[0].options)
    return options.get("timeout")


@pytest.mark.parametrize("timeout", [None, timedelta(0)])
def test_stable_without_timeout_sends_browser_timeout(stub_grpc_channel, timeout):
    sent = timeout_sent_to_node(
        stub_grpc_channel, timedelta(seconds=2), ElementState.stable, timeout
    )
    assert sent == 2000


def test_stable_with_timeout_sends_that_timeout(stub_grpc_channel):
    sent = timeout_sent_to_node(
        stub_grpc_channel,
        timedelta(seconds=2),
        ElementState.stable,
        timedelta(milliseconds=500),
    )
    assert sent == 500


def test_stable_sends_no_timeout_when_browser_timeout_is_zero(stub_grpc_channel):
    sent = timeout_sent_to_node(
        stub_grpc_channel, timedelta(0), ElementState.stable, None
    )
    assert sent is None


@pytest.mark.parametrize("timeout", [None, timedelta(0)])
def test_visible_without_timeout_sends_no_timeout(stub_grpc_channel, timeout):
    sent = timeout_sent_to_node(
        stub_grpc_channel, timedelta(seconds=2), ElementState.visible, timeout
    )
    assert sent is None
