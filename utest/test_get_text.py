from unittest.mock import MagicMock

import pytest

from Browser import Browser
from Browser.generated.playwright_pb2 import Request, Response
from Browser.utils.data_types import ROBOT_FRAMEWORK_BROWSER_NO_SET, TextType


@pytest.fixture
def stub() -> MagicMock:
    stub = MagicMock()
    stub.GetText.return_value = Response.ListString(
        log="Log text", items=["element text", "second text"]
    )
    return stub


def browser_with(stub: MagicMock, stub_grpc_channel, **library_args) -> Browser:
    browser = Browser(**library_args)
    stub_grpc_channel(browser, stub)
    return browser


def sent_request(stub: MagicMock) -> Request.ElementSelectorWithTextType:
    stub.GetText.assert_called_once()
    return stub.GetText.call_args.args[0]


def test_get_text_returns_the_first_item(stub, stub_grpc_channel):
    browser = browser_with(stub, stub_grpc_channel)
    assert browser.get_text("//div") == "element text"


def test_get_text_sends_selector_strict_mode_and_no_text_type(stub, stub_grpc_channel):
    browser = browser_with(stub, stub_grpc_channel)
    browser.get_text("//div")
    assert sent_request(stub) == Request.ElementSelectorWithTextType(
        selector="//div", strict=True, textType=ROBOT_FRAMEWORK_BROWSER_NO_SET
    )


def test_get_text_sends_strict_mode_off(stub, stub_grpc_channel):
    browser = browser_with(stub, stub_grpc_channel, strict=False)
    browser.get_text("//div")
    assert sent_request(stub).strict is False


def test_get_text_sends_selector_with_prefix(stub, stub_grpc_channel):
    browser = browser_with(stub, stub_grpc_channel, selector_prefix="id=main >>")
    browser.get_text("//div")
    assert sent_request(stub).selector == "id=main >> //div"


def test_get_text_sends_text_type_name(stub, stub_grpc_channel):
    browser = browser_with(stub, stub_grpc_channel)
    assert browser.get_text("//div", text_type=TextType.innerHTML) == "element text"
    assert sent_request(stub).textType == "innerHTML"


def test_get_text_returns_all_items_for_all_text_types(stub, stub_grpc_channel):
    browser = browser_with(stub, stub_grpc_channel)
    texts = browser.get_text("//div", text_type=TextType.allInnerTexts)
    assert texts == ["element text", "second text"]
    assert sent_request(stub).textType == "allInnerTexts"
