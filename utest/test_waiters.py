import json
from datetime import timedelta
from unittest.mock import MagicMock

import pytest

from Browser import Browser, ElementState
from Browser.keywords import Waiter


class Response:
    log = "log message"


def test_wait_for_state(ctx: MagicMock, response: MagicMock):
    wait = Waiter(ctx)
    wait._wait_for_elements_state = MagicMock(return_value=Response())  # type: ignore
    result = wait.wait_for_elements_state("id=myText")
    wait._wait_for_elements_state.assert_called_once_with(
        "id=myText", ElementState.visible, None, ctx.strict_mode
    )
    assert isinstance(result, Response)


def test_wait_for_state_error():
    ctx = MagicMock()
    ctx.timeout = 1000
    wait = Waiter(ctx)
    wait._wait_for_elements_state = MagicMock(side_effect=[AssertionError, "one"])
    result = wait.wait_for_elements_state("id=myText")
    assert wait._wait_for_elements_state.call_count == 2
    assert result == "one"


def test_wait_for_function():
    ctx = MagicMock()
    ctx.timeout = 1000
    wait = Waiter(ctx)
    wait._wait_for_function = MagicMock(side_effect=[AssertionError, "10"])
    wait.wait_for_elements_state("id=myText", ElementState.checked)
    assert wait._wait_for_function.call_count == 2
    assert wait._wait_for_function.call_args.args[0] == "e => e.checked"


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
