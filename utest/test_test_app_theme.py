import json
from pathlib import Path
from urllib.request import urlopen

import pytest

from atest.library.test_app_server import ROOT_DIR, http_command, start_test_app

MARKER = 'href="/theme/rfb.css"'
WELCOME = ROOT_DIR / "node" / "dynamic-test-app" / "static" / "welcome.html"


def themed(port: str, token: str) -> list:
    return [*http_command(port, token), "--theme", "rfb"]


def get(port: str, path: str) -> tuple[str, str]:
    with urlopen(f"http://localhost:{port}{path}", timeout=5) as response:
        return response.headers.get_content_type(), response.read().decode("utf-8")


@pytest.fixture(scope="module")
def themed_app(tmp_path_factory):
    server = start_test_app(tmp_path_factory.mktemp("themed"), cmd_builder=themed)
    yield server.port
    server.stop()


@pytest.fixture(scope="module")
def plain_app(tmp_path_factory):
    server = start_test_app(tmp_path_factory.mktemp("plain"))
    yield server.port
    server.stop()


@pytest.mark.parametrize(
    "path",
    ["/static/welcome.html", "/dist/", "/referer.html", "/static/frames/iframes.html"],
)
def test_the_theme_dresses_every_kind_of_page(themed_app, path):
    content_type, body = get(themed_app, path)
    assert content_type == "text/html"
    assert body.count(MARKER) == 1


def test_the_theme_goes_inside_the_head(themed_app):
    _, body = get(themed_app, "/static/welcome.html")
    assert body.index(MARKER) < body.index("</head>")


def test_the_theme_comes_before_the_body_of_a_page_without_head(themed_app):
    _, body = get(themed_app, "/static/frames/left.html")
    assert "<head" not in body.lower()
    assert body.index(MARKER) < body.lower().index("<body")


def test_the_theme_leaves_api_answers_alone(themed_app):
    content_type, body = get(themed_app, "/api/echo/theme")
    assert content_type == "application/json"
    assert json.loads(body)["path"] == "/api/echo/theme"


def test_the_theme_files_are_served(themed_app):
    for path in ["/theme/rfb.css", "/theme/theme.js", "/theme/logo.svg"]:
        _, body = get(themed_app, path)
        assert body, path


def test_without_a_theme_pages_are_served_unchanged(plain_app):
    _, body = get(plain_app, "/static/welcome.html")
    assert body == Path(WELCOME).read_text(encoding="utf-8")
    assert "/theme/" not in get(plain_app, "/referer.html")[1]
