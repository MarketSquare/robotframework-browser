from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from robot.utils import secs_to_timestr

from Browser.generated.playwright_pb2 import Response
from Browser.keywords.promises import Promises

DOWNLOAD = {
    "saveAs": "",
    "suggestedFilename": "f.txt",
    "state": "in_progress",
    "downloadID": "id",
}
LISTENING = Response.Json(log="Listening for download")
CHOOSER_LISTENING = Response.Json(log="Listening for file chooser")


class _Node:
    def __init__(self):
        self.listening = threading.Event()
        self.download_started = threading.Event()

    def WaitForDownload(self, request):
        self.listening.wait()
        yield LISTENING
        self.download_started.wait()
        yield Response.Json(json=json.dumps(DOWNLOAD), log="Download started")


@pytest.fixture
def executor() -> Iterator[ThreadPoolExecutor]:
    executor = ThreadPoolExecutor(max_workers=2)
    yield executor
    executor.shutdown(wait=False, cancel_futures=True)


def _promises(
    node, executor: ThreadPoolExecutor, browser_timeout_ms: float = 10_000
) -> Promises:
    @contextmanager
    def grpc_channel():
        yield node

    promises = Promises.__new__(Promises)
    promises.library = SimpleNamespace(
        playwright=SimpleNamespace(grpc_channel=grpc_channel),
        _unresolved_promises=set(),
        get_timeout=lambda timeout: browser_timeout_ms,
        millisecs_to_timestr=lambda ms: secs_to_timestr(ms / 1000),
    )
    promises._executor = executor
    return promises


def test_returns_only_after_node_listens_for_the_download(executor):
    node = _Node()
    promises = _promises(node, executor)
    returned = threading.Event()
    keyword = threading.Thread(
        target=lambda: (promises.promise_to_wait_for_download(), returned.set())
    )

    keyword.start()
    assert not returned.wait(0.3)
    node.listening.set()
    assert returned.wait(5)
    keyword.join()

    node.download_started.set()
    (promise,) = promises.unresolved_promises
    assert promise.result(5).downloadID == "id"


def test_returns_when_node_fails_before_listening(executor):
    class _FailingNode:
        def WaitForDownload(self, request):
            raise AssertionError("No active page")
            yield

    promises = _promises(_FailingNode(), executor)

    promise = promises.promise_to_wait_for_download()

    with pytest.raises(AssertionError, match="No active page"):
        promise.result(5)


def test_fails_the_promise_when_node_fails_after_listening(executor):
    class _TimingOutNode:
        def WaitForDownload(self, request):
            yield LISTENING
            raise AssertionError("Timeout 3000ms exceeded")

    promises = _promises(_TimingOutNode(), executor)

    promise = promises.promise_to_wait_for_download()

    with pytest.raises(AssertionError, match="Timeout 3000ms exceeded"):
        promise.result(5)


def test_fails_the_promise_when_the_stream_ends_after_listening(executor):
    class _EndingNode:
        def WaitForDownload(self, request):
            yield LISTENING

    promises = _promises(_EndingNode(), executor)

    promise = promises.promise_to_wait_for_download()

    with pytest.raises(AssertionError, match="ended before the download started"):
        promise.result(5)


class _NeverListeningNode:
    def __init__(self):
        self.released = threading.Event()

    def WaitForDownload(self, request):
        self.released.wait()
        yield LISTENING

    def UploadFile(self, request):
        self.released.wait()
        yield CHOOSER_LISTENING


@pytest.fixture
def never_listening() -> Iterator[_NeverListeningNode]:
    node = _NeverListeningNode()
    yield node
    node.released.set()


def test_fails_when_node_does_not_listen_within_twice_the_download_timeout(
    executor, never_listening
):
    promises = _promises(never_listening, executor)

    with pytest.raises(AssertionError, match="download within 400 milliseconds"):
        promises.promise_to_wait_for_download(
            download_timeout=timedelta(milliseconds=200)
        )
    assert promises.unresolved_promises == set()


def test_fails_when_node_does_not_listen_within_twice_the_browser_timeout(
    executor, never_listening
):
    promises = _promises(never_listening, executor, browser_timeout_ms=300)

    with pytest.raises(AssertionError, match="download within 600 milliseconds"):
        promises.promise_to_wait_for_download()


class _UploadNode:
    def __init__(self):
        self.listening = threading.Event()
        self.chooser_opened = threading.Event()
        self.paths: list[str] = []

    def UploadFile(self, request):
        self.paths.append(request.path)
        self.listening.wait()
        yield CHOOSER_LISTENING
        self.chooser_opened.wait()
        yield Response.Json(log="Successfully uploaded file")


def test_upload_returns_only_after_node_listens_for_the_file_chooser(executor):
    node = _UploadNode()
    promises = _promises(node, executor)
    returned = threading.Event()
    keyword = threading.Thread(
        target=lambda: (promises.promise_to_upload_file(__file__), returned.set())
    )

    keyword.start()
    assert not returned.wait(0.3)
    node.listening.set()
    assert returned.wait(5)
    keyword.join()

    node.chooser_opened.set()
    (promise,) = promises.unresolved_promises
    assert promise.result(5) == "Successfully uploaded file"
    assert node.paths == [str(Path(__file__).resolve())]


def test_upload_returns_when_node_fails_before_listening(executor):
    class _FailingNode:
        def UploadFile(self, request):
            raise AssertionError("No page open.")
            yield

    promises = _promises(_FailingNode(), executor)

    promise = promises.promise_to_upload_file(__file__)

    with pytest.raises(AssertionError, match="No page open."):
        promise.result(5)


def test_upload_fails_the_promise_when_node_fails_after_listening(executor):
    class _TimingOutNode:
        def UploadFile(self, request):
            yield CHOOSER_LISTENING
            raise AssertionError("Timeout 3000ms exceeded")

    promises = _promises(_TimingOutNode(), executor)

    promise = promises.promise_to_upload_file(__file__)

    with pytest.raises(AssertionError, match="Timeout 3000ms exceeded"):
        promise.result(5)


def test_upload_fails_the_promise_when_the_stream_ends_after_listening(executor):
    class _EndingNode:
        def UploadFile(self, request):
            yield CHOOSER_LISTENING

    promises = _promises(_EndingNode(), executor)

    promise = promises.promise_to_upload_file(__file__)

    with pytest.raises(AssertionError, match="ended before a file chooser opened"):
        promise.result(5)


def test_upload_fails_when_node_does_not_listen_within_twice_the_browser_timeout(
    executor, never_listening
):
    promises = _promises(never_listening, executor, browser_timeout_ms=300)

    with pytest.raises(AssertionError, match="file chooser within 600 milliseconds"):
        promises.promise_to_upload_file(__file__)
    assert promises.unresolved_promises == set()


class _CancellableStream:
    def __init__(self):
        self.cancelled = threading.Event()
        self.finished = threading.Event()

    def __iter__(self):
        return self

    def __next__(self):
        self.cancelled.wait()
        self.finished.set()
        raise StopIteration

    def cancel(self):
        self.cancelled.set()
        return True


def test_cancels_download_rpc_when_node_does_not_listen_in_time(executor):
    stream = _CancellableStream()

    class _StalledNode:
        def WaitForDownload(self, request):
            return stream

    promises = _promises(_StalledNode(), executor)

    with pytest.raises(AssertionError, match="download within 200 milliseconds"):
        promises.promise_to_wait_for_download(
            download_timeout=timedelta(milliseconds=100)
        )

    assert stream.cancelled.wait(5)
    assert stream.finished.wait(5)
    assert promises.unresolved_promises == set()


def test_cancels_upload_rpc_when_node_does_not_listen_in_time(executor):
    stream = _CancellableStream()

    class _StalledNode:
        def UploadFile(self, request):
            return stream

    promises = _promises(_StalledNode(), executor, browser_timeout_ms=100)

    with pytest.raises(AssertionError, match="file chooser within 200 milliseconds"):
        promises.promise_to_upload_file(__file__)

    assert stream.cancelled.wait(5)
    assert stream.finished.wait(5)
    assert promises.unresolved_promises == set()


def test_cancels_rpc_returned_after_timeout_already_fired(executor):
    stream = _CancellableStream()
    release_rpc = threading.Event()

    class _LateRpcNode:
        def UploadFile(self, request):
            release_rpc.wait()
            return stream

    promises = _promises(_LateRpcNode(), executor, browser_timeout_ms=100)

    with pytest.raises(AssertionError, match="file chooser within 200 milliseconds"):
        promises.promise_to_upload_file(__file__)

    release_rpc.set()
    assert stream.cancelled.wait(5)
    assert promises.unresolved_promises == set()
