import json
from datetime import timedelta
from unittest.mock import MagicMock

from Browser import ElementState
from Browser.keywords import Waiter


class Response:
    log = "log message"


def test_wait_for_state(ctx: MagicMock, response: MagicMock):
    wait = Waiter(ctx)
    wait._wait_for_elements_state = MagicMock(return_value=Response())  # type: ignore
    wait.wait_for_elements_state("id=myText")


def test_wait_for_state_error():
    ctx = MagicMock()
    ctx.timeout = 1000
    wait = Waiter(ctx)
    wait._wait_for_elements_state = MagicMock(side_effect=[AssertionError, "one"])
    wait.wait_for_elements_state("id=myText")


def test_wait_for_function():
    ctx = MagicMock()
    ctx.timeout = 1000
    wait = Waiter(ctx)
    wait._wait_for_function = MagicMock(side_effect=[AssertionError, "10"])
    wait.wait_for_elements_state("id=myText", ElementState.checked)


def test_wait_for_elements_state_always_sends_timeout(ctx: MagicMock):
    ctx.timeout = 2500
    ctx.resolve_selector.side_effect = lambda selector: selector
    ctx.get_timeout.side_effect = lambda timeout: int(timeout.total_seconds() * 1000)
    stub = ctx.playwright.grpc_channel.return_value.__enter__.return_value
    stub.WaitForElementsState.return_value = Response()
    wait = Waiter(ctx)

    wait._wait_for_elements_state("#victim", ElementState.stable, None)
    request_default = stub.WaitForElementsState.call_args.args[0]
    assert json.loads(request_default.options) == {"state": "stable", "timeout": 2500}

    wait._wait_for_elements_state("#victim", ElementState.stable, timedelta(0))
    request_zero = stub.WaitForElementsState.call_args.args[0]
    assert json.loads(request_zero.options) == {"state": "stable", "timeout": 0}

    wait._wait_for_elements_state("#victim", ElementState.stable, timedelta(seconds=3))
    request_explicit = stub.WaitForElementsState.call_args.args[0]
    assert json.loads(request_explicit.options) == {"state": "stable", "timeout": 3000}
