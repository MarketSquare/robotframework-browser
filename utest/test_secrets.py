import json
import os
import re
from unittest.mock import MagicMock

import pytest
from robot.libraries.BuiltIn import RobotNotRunningError
from robot.utils.error import ErrorDetails

import Browser
import Browser.keywords as interaction
from Browser.base.cache import ContextCache
from Browser.base.librarycomponent import LibraryComponent
from Browser.generated.playwright_pb2 import Response as GrpcResponse

ERROR_MESSAGE = (
    "Direct assignment of values or variables as 'secret' is not allowed. "
    "Use special variable syntax ($var instead of ${var}) "
    "to prevent variable values from being spoiled."
)


class Response:
    log = "log message"


@pytest.fixture
def browser(tmpdir):
    Browser.Browser._output_dir = tmpdir
    browser = Browser.Browser()
    yield browser
    browser.close_browser("ALL")


def test_fill_secret_in_plain_text(monkeypatch):
    ctx = MagicMock()
    ctx.presenter_mode = False
    secrets = interaction.Interaction(ctx)
    secrets._fill_text = MagicMock(return_value=Response())
    monkeypatch.setattr(secrets, "robot_running", True)
    with pytest.raises(ValueError, match=re.escape(ERROR_MESSAGE)):
        secrets.fill_secret("selector", "password")
    secrets._fill_text.assert_not_called()


def test_type_secret_in_plain_text(monkeypatch):
    ctx = MagicMock()
    ctx.presenter_mode = False
    secrets = interaction.Interaction(ctx)
    secrets._type_text = MagicMock(return_value=Response())
    monkeypatch.setattr(secrets, "robot_running", True)
    with pytest.raises(ValueError, match=re.escape(ERROR_MESSAGE)):
        secrets.type_secret("selector", "password")
    secrets._type_text.assert_not_called()


def test_type_secret_with_prefix(monkeypatch):
    ctx = MagicMock()
    ctx.presenter_mode = False
    secrets = interaction.Interaction(ctx)
    secrets._type_text = MagicMock(return_value=Response())
    monkeypatch.setattr(secrets, "robot_running", True)
    monkeypatch.setattr(
        "Browser.base.librarycomponent.get_variable_value",
        lambda name, default=None: "rf_secret" if name == "$password" else default,
    )
    monkeypatch.setenv("password", "env_secret")
    mock_warn = MagicMock()
    monkeypatch.setattr("Browser.base.librarycomponent.logger.warn", mock_warn)

    secrets.type_secret("selector", "$password")
    assert secrets._type_text.call_args.args[:2] == ("selector", "rf_secret")
    secrets.type_secret("selector", "%password")
    assert secrets._type_text.call_args.args[:2] == ("selector", "env_secret")
    mock_warn.assert_not_called()


def test_fill_secret_with_prefix(monkeypatch):
    ctx = MagicMock()
    ctx.presenter_mode = False
    secrets = interaction.Interaction(ctx)
    secrets._fill_text = MagicMock(return_value=Response())
    monkeypatch.setattr(secrets, "robot_running", True)
    monkeypatch.setattr(
        "Browser.base.librarycomponent.get_variable_value",
        lambda name, default=None: "rf_secret" if name == "$password" else default,
    )
    monkeypatch.setenv("password", "env_secret")
    mock_warn = MagicMock()
    monkeypatch.setattr("Browser.base.librarycomponent.logger.warn", mock_warn)

    secrets.fill_secret("selector", "$password")
    assert secrets._fill_text.call_args.args[:2] == ("selector", "rf_secret")
    secrets.fill_secret("selector", "%password")
    assert secrets._fill_text.call_args.args[:2] == ("selector", "env_secret")
    mock_warn.assert_not_called()


def test_fill_secret_reformat_error():
    ctx = MagicMock()
    secrets = interaction.Interaction(ctx)

    def raiser(*args, **kwargs):
        raise Exception("Failure filling: PWD")

    secrets._fill_text = raiser
    secrets.resolve_secret = lambda *args: "PWD"

    with pytest.raises(Exception) as excinfo:
        secrets.fill_secret("selector", "$password")

    assert str(excinfo.value) == "Failure filling: ***"
    assert "PWD" not in ErrorDetails(excinfo.value).traceback


def test_type_secret_reformat_error():
    ctx = MagicMock()
    secrets = interaction.Interaction(ctx)

    def raiser(*args, **kwargs):
        raise Exception("Failure typing: PWD")

    secrets._type_text = raiser
    secrets.resolve_secret = lambda *args: "PWD"

    with pytest.raises(Exception) as excinfo:
        secrets.type_secret("selector", "$password")

    assert str(excinfo.value) == "Failure typing: ***"
    assert "PWD" not in ErrorDetails(excinfo.value).traceback


def test_http_credentials_in_new_context(monkeypatch, tmpdir, stub_grpc_channel):
    monkeypatch.setattr(Browser.Browser, "_output_dir", tmpdir)
    monkeypatch.setattr(Browser.Browser, "_context_cache", ContextCache())
    monkeypatch.setenv("RFB_TEST_USERNAME", "USERNAME")
    monkeypatch.setenv("RFB_TEST_PWD", "PWD")
    stub = MagicMock()
    stub.NewContext.return_value = GrpcResponse.NewContextResponse(
        id="context=1",
        log="Something here",
        contextOptions=json.dumps(
            {"httpCredentials": {"username": "USERNAME", "password": "PWD"}}
        ),
        newBrowser=True,
    )
    browser = Browser.Browser()
    stub_grpc_channel(browser, stub)

    context_id = browser.new_context(
        httpCredentials={"username": "%RFB_TEST_USERNAME", "password": "%RFB_TEST_PWD"}
    )

    assert context_id == "context=1"
    sent_options = json.loads(stub.NewContext.call_args.args[0].rawOptions)
    assert sent_options["httpCredentials"] == {
        "username": "USERNAME",
        "password": "PWD",
    }


def test_creds_from_python(browser):
    with pytest.raises(RobotNotRunningError):
        browser.new_context(
            httpCredentials={"username": "$name}", "password": "$password"}
        )

    ctx_id = browser.new_context(
        httpCredentials={"username": "name}", "password": "password"}
    )
    assert ctx_id

    ctx_id = browser.new_context(
        httpCredentials={"username": "%name", "password": "%password"}
    )
    assert ctx_id


def test_robot_running():
    lib = MagicMock()
    component = LibraryComponent(lib)
    assert component.robot_running is False


def test_resolve_secret():
    arg_name = "httpCredentials"
    secret_variable = {"password": "%password", "username": "%name"}
    lib = MagicMock()
    component = LibraryComponent(lib)
    secret = component.resolve_secret(secret_variable, arg_name)
    assert secret == secret_variable

    os.environ["name"] = "foo"
    os.environ["password"] = "bar"
    secret = component.resolve_secret(secret_variable, arg_name)
    assert secret == {"password": "bar", "username": "foo"}
