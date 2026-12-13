from unittest.mock import MagicMock

from Browser import ElementState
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
