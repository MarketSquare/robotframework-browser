"""The temporary trace directories are removed without a Robot Framework run, see #5153."""

import json
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock, patch

import pytest

import Browser


class PlaywrightSide:
    """Keeps the open browsers, and creates their trace directories as Playwright does."""

    def __init__(self):
        self.traces = {}
        self.open = []

    def NewBrowser(self, request, **_kwargs):  # noqa: N802
        browser_id = f"browser={len(self.traces) + 1}"
        traces = Path(json.loads(request.rawOptions)["tracesDir"])
        (traces / "resources").mkdir(parents=True)
        self.traces[browser_id] = traces
        self.open.append(browser_id)
        return MagicMock(body=browser_id, log="")

    def GetBrowserCatalog(self, _request, **_kwargs):  # noqa: N802
        return MagicMock(json=json.dumps([{"id": id_} for id_ in self.open]))

    def CloseBrowser(self, _request, **_kwargs):  # noqa: N802
        return MagicMock(body=self.open.pop(), log="")

    def CloseAllBrowsers(self, _request, **_kwargs):  # noqa: N802
        self.open.clear()
        return MagicMock(log="")


@pytest.fixture
def playwright_side():
    return PlaywrightSide()


@pytest.fixture
def library(playwright_side, stub_grpc_channel, tmp_path):
    """Library with two open browsers, used without Robot Framework."""
    library = Browser.Browser()
    stub_grpc_channel(library, playwright_side)
    with patch("Browser.Browser.outputdir", new_callable=PropertyMock) as outputdir:
        outputdir.return_value = str(tmp_path)
        library.new_browser(reuse_existing=False)
        library.new_browser(reuse_existing=False)
        yield library


def existing_traces(playwright_side):
    return [id_ for id_, path in playwright_side.traces.items() if path.exists()]


def test_close_browser_removes_only_its_own_traces(library, playwright_side):
    library.close_browser()
    assert existing_traces(playwright_side) == ["browser=1"]


def test_close_all_browsers_removes_all_traces(library, playwright_side):
    library.close_browser("ALL")
    assert existing_traces(playwright_side) == []


def test_close_context_keeps_traces_of_open_browsers(library, playwright_side):
    library._playwright_state._get_browser_ids = lambda _browser: []
    library.close_context()
    assert existing_traces(playwright_side) == ["browser=1", "browser=2"]


def test_close_context_that_closes_its_browser_removes_its_traces(
    library, playwright_side
):
    """A persistent context is the only context of its browser and closes it."""

    def closed_with_its_context(_browser):
        playwright_side.open.remove("browser=1")
        return []

    library._playwright_state._get_browser_ids = closed_with_its_context
    library.close_context()
    assert existing_traces(playwright_side) == ["browser=2"]
