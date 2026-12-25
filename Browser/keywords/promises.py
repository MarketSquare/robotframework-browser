# Copyright 2020-     Robot Framework Foundation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import json
import re
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import timedelta
from os import PathLike
from pathlib import Path
from sys import maxsize
from threading import Event, Lock
from time import monotonic, sleep
from typing import Any

from robot.api.deco import keyword
from robot.utils import DotDict

from ..base import LibraryComponent
from ..generated.playwright_pb2 import Request, Response
from ..utils import DownloadInfo, logger
from ..utils.data_types import RobotTypeConverter as TypeConverter


class _EventWaitCancellation:
    def __init__(self) -> None:
        self._lock = Lock()
        self._cancelled = False
        self._listening = False
        self._call: Any = None

    @property
    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def attach(self, call: Any) -> bool:
        with self._lock:
            self._call = call
            if not self._cancelled:
                return True
        self._cancel_call(call)
        return False

    def mark_listening(self, listening: Event) -> bool:
        with self._lock:
            if self._cancelled:
                return False
            self._listening = True
            listening.set()
            return True

    def cancel(self) -> bool:
        with self._lock:
            if self._listening:
                return False
            self._cancelled = True
            call = self._call
        if call is not None:
            self._cancel_call(call)
        return True

    @staticmethod
    def _cancel_call(call: Any) -> None:
        cancel = getattr(call, "cancel", None)
        if callable(cancel):
            cancel()


class Promises(LibraryComponent):
    def __init__(self, library):
        LibraryComponent.__init__(self, library)
        self._executor = ThreadPoolExecutor(max_workers=256)

    @keyword(tags=("Wait",))
    def promise_to(self, kw: str, *args) -> Future:
        """Wrap a Browser library keyword and make it a promise.

        The promised keyword is started in the background.
        Test execution continues without waiting for ``kw`` to finish.

        Returns a reference to the promised keyword. Use `Wait For` or
        `Wait For All Promises` to wait for its result. Promises that are never
        waited for are waited for automatically at the end of the test, and a
        warning is logged.

        Only Browser library keywords can be promised, any other keyword name
        fails the keyword.

        *Arguments:*
          - ``kw``: Keyword that will run asynchronously in the background.
          - ``*args``: Keyword arguments as normally used.

        Example:
        | ${promise}=     `Promise To`            Wait For Response     matcher=     timeout=3
        | `Click`           \\#delayed_request
        | ${body}=        `Wait For`              ${promise}

        [https://forum.robotframework.org/t//4312|Comment >>]
        """
        promise: Future = Future()
        known_keyword = self.get_known_keyword(kw)
        if not known_keyword:
            raise ValueError(
                f"Unknown keyword '{kw}'! 'Promise To' can only be used with Browser keywords."
            )
        positional, named = self.resolve_arguments(known_keyword, *args)
        promise = self._executor.submit(
            self.library.keywords[known_keyword], *positional, **(named or {})
        )
        self.unresolved_promises.add(promise)
        while not (promise.running() or promise.done()):
            sleep(0.01)
        return promise

    def get_known_keyword(self, kw: str) -> str:
        normalized_kw = self.normalized_keyword_name(kw)
        for keyword_name in self.library.get_keyword_names():
            if normalized_kw == self.normalized_keyword_name(keyword_name):
                return keyword_name
        return ""

    def normalized_keyword_name(self, kw: str) -> str:
        """Returns normalized keyword name.

        Keyword name is normalized by removing spaces and converting to lower case.
        """
        return kw.lower().replace(" ", "").replace("_", "")

    def resolve_arguments(self, kw: str, *args):
        positional: list[Any] = []
        named: dict[str, Any] = {}
        logger.debug(f"*args {args}")

        arg_names = []
        index_of_varargs = maxsize
        for index, argument in enumerate(self.library.get_keyword_arguments(kw)):
            arg_name = argument[0] if isinstance(argument, tuple) else argument
            match = re.fullmatch(r"^\*(\w.*)", arg_name)
            if match:
                index_of_varargs = index
                arg_name = match.group(1)
            arg_names.append(arg_name)

        for index, arg in enumerate(args):
            if not isinstance(arg, str):
                # Only a string can be name=value; anything else, e.g. ${None},
                # is a positional value, converted like any other.
                if named:
                    raise ValueError(
                        f"Positional argument {arg!r} for keyword '{kw}' "
                        "follows named arguments."
                    )
                positional.append(
                    self.convert_keyword_arg(
                        kw, arg_names[min(index, index_of_varargs)], arg
                    )
                )
                continue
            arg_name, has_equal, arg_value = arg.partition("=")
            arg_name = arg_name.strip()
            arg_value = arg_value.strip()

            if not named and (not has_equal or arg_name not in arg_names):
                positional.append(
                    self.convert_keyword_arg(
                        kw, arg_names[min(index, index_of_varargs)], arg
                    )
                )
            elif arg_name in arg_names:
                named[arg_name] = self.convert_keyword_arg(kw, arg_name, arg_value)
            else:
                raise ValueError(
                    f"Invalid argument '{arg_name}' for keyword '{kw}'. "
                    f"Valid arguments are: {', '.join(arg_names)}"
                )

        logger.debug(
            f"named arguments: {named}, positional arguments: {tuple(positional)}"
        )
        return tuple(positional), named

    def convert_keyword_arg(self, kw: str, arg_name: str, arg_value: Any) -> Any:
        argument_type = self.library.get_keyword_types(kw).get(arg_name)
        if argument_type is not None:
            converter = TypeConverter.converter_for(argument_type)
            return (
                converter.convert(name=arg_name, value=arg_value)
                if converter
                else arg_value
            )
        return arg_value

    @keyword(tags=("Wait", "BrowserControl"))
    def promise_to_wait_for_download(
        self,
        saveAs: str = "",
        wait_for_finished: bool = True,
        download_timeout: timedelta | None = None,
    ) -> Future:
        """Returns a promise that waits for the next download event on the page.

        The keyword returns once the page listens for the download, so a download
        that the next keyword starts is caught. The keyword fails if the page does not
        start listening within twice ``download_timeout``, or twice the browser timeout
        if that is not set.

        To enable downloads the context's ``acceptDownloads`` needs to be true.

        With the default file path downloaded files are deleted when the context the download happened in is closed.

        If browser is connected remotely with `Connect To Browser` then ``saveAs`` must be set to store it locally where the browser runs!

        *Arguments:*
          - ``saveAs``: Defines path where the file is saved persistently. File will
                also temporarily be saved in playwright context's default download
                location. If empty, generated unique path (GUID) is used and file is
                deleted when the context is closed.
          - ``wait_for_finished``: If true, promise will wait for download to finish. If
                false, promise will resolve immediately after download has started.
          - ``download_timeout``: Maximum total time for the download to start and
                finish, counted from the moment the promise is created. If the download
                does not start within this time, the keyword fails. If it starts but
                does not finish, it is cancelled and the keyword fails. If
                ``wait_for_finished`` is ``False``, only the start is limited. If not
                set, the download must start within the browser timeout, see `Set
                Browser Timeout`, and there is no limit for it to finish.

        Keyword returns dictionary of type `DownloadInfo` which contains downloaded file path
        and suggested filename as well as state and downloadID.
        Example:
        | {
        |   "saveAs": "/tmp/robotframework-browser/downloads/2f1b3b7c-1b1b-4b1b-9b1b-1b1b1b1b1b1b",
        |   "suggestedFilename": "downloaded_file.txt",
        |   "state": "finished",
        |   "downloadID": None
        | }

        If ``wait_for_finished`` is ``False``, ``saveAs`` is an empty string, ``state`` is
        ``in_progress`` and ``downloadID`` contains an id which can be used with
        `Get Download State` to check the download later.

        The keyword `New Browser` has a ``downloadsPath`` setting which can be used to set the default download directory.
        If ``saveAs`` is set to a relative path, the file will be saved relative to the browser's ``downloadsPath`` setting or if that is not set, relative to the
        Playwright's working directory. If ``saveAs`` is set to an absolute path, the file will be saved to that absolute path independent of ``downloadsPath``.

        Set ``download_timeout`` when the download can take longer than the browser timeout,
        for example when the server generates the file before sending it.

        If the URL for the file to download shall be used, `Download` keyword may be a simpler alternative way to download the file.

        The waited promise returns a dictionary which contains saveAs and suggestedFilename as keys. The saveAs contains
        the location where the file is downloaded and suggestedFilename contains the suggested name for the download.
        The suggestedFilename is typically computed by the browser from the Content-Disposition response header
        or the download attribute. See the spec on [https://html.spec.whatwg.org/#downloading-resources|whatwg].
        Different browsers can use different logic for computing it.

        Example usage:
        | `New Context`            acceptDownloads=True
        | `New Page`               ${LOGIN_URL}
        | ${dl_promise}          `Promise To Wait For Download`    /path/to/download/file.name    download_timeout=30s
        | `Click`                  id=file_download
        | ${file_obj}=           `Wait For`    ${dl_promise}
        | File Should Exist      ${file_obj}[saveAs]
        | Should Be True         ${file_obj.suggestedFilename}

        [https://forum.robotframework.org/t//4314|Comment >>]
        """
        timeout_ms = (
            int(download_timeout.total_seconds() * 1000) if download_timeout else 0
        )
        return self._promise_event_wait(
            "download",
            timeout_ms or self.get_timeout(None),
            self._wait_for_download,
            saveAs=saveAs,
            wait_for_finish=wait_for_finished,
            download_timeout=timeout_ms,
        )

    def _promise_event_wait(
        self, event: str, keyword_timeout_ms: float, body: Callable[..., Any], **kwargs
    ) -> Future:
        listening = Event()
        cancellation = _EventWaitCancellation()
        promise = self._executor.submit(body, listening, cancellation, **kwargs)
        self.unresolved_promises.add(promise)
        listen_timeout_ms = 2 * keyword_timeout_ms
        listen_deadline = monotonic() + listen_timeout_ms / 1000
        while not listening.wait(0.01):
            if monotonic() > listen_deadline:
                if not cancellation.cancel():
                    break
                promise.cancel()
                self.unresolved_promises.discard(promise)
                raise AssertionError(
                    f"Could not start waiting for the {event} within "
                    f"{self.millisecs_to_timestr(listen_timeout_ms)}."
                )
        return promise

    def _event_wait_result(
        self,
        listening: Event,
        cancellation: _EventWaitCancellation,
        rpc: Callable[[Any], Iterator[Response.Json]],
        ended_early: str,
    ) -> Response.Json:
        try:
            if cancellation.is_cancelled:
                raise AssertionError(ended_early)
            with self.playwright.grpc_channel() as stub:
                messages = rpc(stub)
                if not cancellation.attach(messages):
                    raise AssertionError(ended_early)
                listening_message = next(messages, None)
                if not cancellation.mark_listening(listening):
                    cancellation.cancel()
                    raise AssertionError(ended_early)
                response = next(messages, None)
                if listening_message is None or response is None:
                    raise AssertionError(ended_early)
        finally:
            listening.set()
        logger.debug(listening_message.log)
        return response

    def _wait_for_download(
        self,
        listening: Event,
        cancellation: _EventWaitCancellation,
        saveAs: str = "",
        wait_for_finish: bool = True,
        download_timeout: int = 0,
    ) -> DownloadInfo:
        response = self._event_wait_result(
            listening,
            cancellation,
            lambda stub: stub.WaitForDownload(
                Request().DownloadOptions(
                    path=str(Path(saveAs)) if saveAs else "",
                    downloadTimeout=download_timeout,
                    waitForFinish=wait_for_finish,
                )
            ),
            "Waiting for the download ended before the download started.",
        )
        logger.info(response.log)
        return DotDict(json.loads(response.json))

    @keyword(tags=("Wait",))
    def wait_for(self, *promises: Future):
        """Waits for promises to finish and returns results from them.

        Returns a single result if only one promise is waited for. Otherwise it
        returns a list of results in the same order as the promises were given.
        If one of the promises fails, then this keyword will fail.

        See `Promise To` for more information about promises.

        For general waiting of elements please see `Implicit waiting`.

        *Arguments:*
          - ``promises``: Promises to wait for.

        Example:
        | ${promise}=    `Promise To`            `Wait For Response`     matcher=     timeout=3
        | `Click`         \\#delayed_request
        | ${body}=       `Wait For`              ${promise}

        [https://forum.robotframework.org/t//4342|Comment >>]
        """
        self.unresolved_promises -= {*promises}
        if len(promises) == 1:
            return promises[0].result()
        return [promise.result() for promise in promises]

    @keyword(tags=("Wait",))
    def wait_for_all_promises(self):
        """Waits for all promises to finish.

        Waits for all promises which have been created but not yet waited for
        with `Wait For`. If one of the promises fails, then this keyword will fail.

        Example:
        | `Promise To`               Wait For Response     matcher=     timeout=3
        | `Click`                    \\#delayed_request
        | `Wait For All Promises`

        [https://forum.robotframework.org/t//4344|Comment >>]
        """
        self.wait_for(*self.unresolved_promises)

    @keyword(tags=("Setter", "PageContent"))
    def promise_to_upload_file(self, path: PathLike) -> Future:
        """Returns a promise that resolves when the file from ``path`` has been uploaded.

        The file from ``path`` is uploaded into the next file chooser dialog on the page.

        The keyword returns once the page listens for the file chooser, so a file chooser
        that the next keyword opens is caught. The keyword fails if the page does not
        start listening within twice the browser timeout.

        The keyword fails immediately if ``path`` does not point to an existing file.
        The promise fails if no file chooser dialog is opened within the timeout.

        *Arguments:*
          - ``path``: Path to file to be uploaded.

        Example use:

        | ${promise}=    `Promise To Upload File`    ${CURDIR}/test_upload_file.txt
        | `Click`          id=open_file_chooser_button
        | ${upload_result}=    `Wait For`    ${promise}

        Alternatively, you can use the `Upload File By Selector` keyword.

        [https://forum.robotframework.org/t//4313|Comment >>]
        """
        p = Path(path)
        if not p.is_file():
            raise ValueError(f"Nonexistent input file path '{p.resolve()}'")
        return self._promise_event_wait(
            "file chooser",
            self.get_timeout(None),
            self._upload_file,
            path=str(p.resolve()),
        )

    def _upload_file(
        self, listening: Event, cancellation: _EventWaitCancellation, path: str
    ) -> str:
        response = self._event_wait_result(
            listening,
            cancellation,
            lambda stub: stub.UploadFile(Request().FilePath(path=path)),
            "Waiting for the file chooser ended before a file chooser opened.",
        )
        logger.debug(response.log)
        return response.log
