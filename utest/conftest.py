import warnings
from contextlib import contextmanager

import pytest

from atest.library.test_app_server import ROOT_DIR, start_test_app


@contextmanager
def _channel_to(stub):
    yield stub


@pytest.fixture
def stub_grpc_channel():
    def connect(browser, stub):
        browser.playwright.grpc_channel = lambda *args, **kwargs: _channel_to(stub)

    return connect


@pytest.fixture(scope="session")
def test_app_url():
    server = start_test_app(ROOT_DIR / "utest" / "output" / "test-app")
    for attempt in server.failed_attempts:
        warnings.warn(f"Test App start was retried, {attempt}", stacklevel=1)
    yield f"http://localhost:{server.port}"
    server.stop()
