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

import atexit
import contextlib
import ipaddress
import os
import platform
import signal
import sys
import time
from functools import cached_property
from pathlib import Path
from subprocess import DEVNULL, STDOUT, CalledProcessError, Popen, run
from typing import TYPE_CHECKING, TextIO

import grpc  # type: ignore[import-untyped]

from Browser.entry.constant import (
    PLAYWRIGHT_BROWSERS_PATH,
    ensure_playwright_browsers_path,
)
from Browser.generated import playwright_pb2_grpc
from Browser.generated.playwright_pb2 import Request

from .base import LibraryComponent
from .utils import (
    AutoClosingLevel,
    PlaywrightLogTypes,
    close_process_tree,
    find_free_port,
    logger,
)

if TYPE_CHECKING:
    from .browser import Browser


NO_HTTP_PROXY_OPTIONS = (("grpc.enable_http_proxy", 0),)


def is_local_host(host: str | None) -> bool:
    if not host:
        return True
    hostname = host.strip().strip("[]").lower()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


PORT_TAKEN_ATTEMPTS = 3
# The exit code of the wrapper when its port was taken, see bind-exit-code.ts.
PORT_TAKEN_EXIT_CODE = 3


class PortTakenError(RuntimeError):
    """Another Playwright process answers on the port this one was started on."""


def _health_pid(response) -> int | None:
    """The process id a Health response names, ``None`` from an older wrapper."""
    parts = str(getattr(response, "body", "")).split()
    if len(parts) == 2 and parts[0] == "OK" and parts[1].isdigit():  # noqa: PLR2004
        return int(parts[1])
    return None


def grpc_channel_options(host: str | None) -> tuple[tuple[str, int], ...]:
    """Return the gRPC channel options for reaching the Playwright process.

    grpc-python routes even a loopback channel through ``http_proxy``/``https_proxy``,
    which breaks the connection in containers that set them. A remote Playwright
    process keeps the proxy, where it may well be the intended route.
    """
    return NO_HTTP_PROXY_OPTIONS if is_local_host(host) else ()


def _log_load_report(error: grpc.RpcError):
    trailing_metadata = getattr(error, "trailing_metadata", lambda: None)
    for key, value in trailing_metadata() or ():
        if key == "load-report-bin":
            logger.info(value.decode("utf-8", errors="replace"))


def batteries_grpc_server():
    try:
        from BrowserBatteries import start_grpc_server  # noqa: PLC0415
    except ImportError:
        return None
    return start_grpc_server


def spawn_wrapper_process(  # noqa: PLR0917
    node_executable: "str | Path",
    script: Path,
    cwd: Path,
    logfile: TextIO,
    host: str,
    port: str,
    enable_playwright_debug: "PlaywrightLogTypes | bool",
    coverage_output: Path | None = None,
) -> Popen:
    """Start the NodeJS side of the library and return the running process.

    The only difference between the two distributions is which NodeJS runs the
    wrapper and where the wrapper lives: the Browser library uses whatever
    `node` is on PATH, BrowserBatteries the one inside its own wheel. Everything
    else - debug options, coverage, the browsers path - has to behave the same,
    so it lives here rather than in two copies that drift. It already had:
    BrowserBatteries refused to honour
    ROBOT_FRAMEWORK_BROWSER_NODE_DEBUG_OPTIONS until the NodeJS bundled in it
    stopped being a pkg binary, and NODE_V8_COVERAGE was silently ignored there
    for as long as the two were separate.
    """
    logger.info(f"Starting Browser process {script} using at {host}:{port}")
    if enable_playwright_debug == PlaywrightLogTypes.playwright:
        logger.trace("Enabling Playwright debug logging")
        os.environ["DEBUG"] = "pw:api"
    node_args = [str(node_executable)]
    node_debug_options = os.environ.get("ROBOT_FRAMEWORK_BROWSER_NODE_DEBUG_OPTIONS")
    if node_debug_options:
        node_args.extend(node_debug_options.split(","))
    node_args.extend([str(script), host, port])
    if not os.environ.get(PLAYWRIGHT_BROWSERS_PATH):
        logger.trace(f"Setting {PLAYWRIGHT_BROWSERS_PATH} to '0'")
        os.environ[PLAYWRIGHT_BROWSERS_PATH] = "0"
    node_env = dict(os.environ)
    if (
        coverage_output is not None
        and os.environ.get("ROBOT_FRAMEWORK_BROWSER_NODE_COVERAGE") == "1"
        and sys.platform != "win32"
    ):
        v8_coverage_dir = Path(
            os.environ.get("NODE_V8_COVERAGE") or coverage_output / "node-v8-coverage"
        )
        v8_coverage_dir.mkdir(parents=True, exist_ok=True)
        node_env["NODE_V8_COVERAGE"] = str(v8_coverage_dir)
        logger.info(f"V8 coverage enabled, writing to {v8_coverage_dir}")
    logger.trace(f"Node startup parameters: {node_args}")
    return Popen(
        node_args,
        shell=False,
        cwd=cwd,
        env=node_env,
        stdout=logfile,
        stderr=STDOUT,
    )


class Playwright(LibraryComponent):
    """A wrapper for communicating with nodejs Playwright process."""

    port: str | None
    _node_dependencies_checked = False

    def __init__(
        self,
        library: "Browser",
        enable_playwright_debug: PlaywrightLogTypes | bool,
        host: str | None = None,
        port: int | None = None,
        playwright_log: Path | TextIO | None = Path(Path.cwd()),
    ):
        LibraryComponent.__init__(self, library)
        self.enable_playwright_debug = enable_playwright_debug
        self.host = str(host) if host else None
        self.port = str(port) if port else None
        self.ensure_node_dependencies()
        self.playwright_log = playwright_log

    @cached_property
    def _playwright_process(self) -> Popen | None:
        startup_attempts = 2 if platform.system() == "Darwin" else 1
        attempt = 0
        while True:
            attempt += 1
            process = self.start_playwright()
            try:
                self.wait_until_server_up(process)
                atexit.register(self.close)
                if platform.system() == "Darwin":
                    time.sleep(
                        1
                    )  # To overcome problem with macOS Sonoma and hanging process
            except RuntimeError as err:
                if process:
                    close_process_tree(process)
                # Reset host/port so next attempt starts a fresh process on a fresh port.
                self.host = None
                self.port = None
                allowed = (
                    PORT_TAKEN_ATTEMPTS
                    if isinstance(err, PortTakenError)
                    else startup_attempts
                )
                if attempt >= allowed:
                    raise
                logger.info(f"Retrying Playwright startup after: {err}")
                time.sleep(0.25)
            else:
                return process

    @cached_property
    def _rfbrowser_dir(self) -> Path:
        return Path(__file__).parent

    @cached_property
    def _browser_wrapper_dir(self) -> Path:
        return self._rfbrowser_dir / "wrapper"

    def ensure_node_dependencies(self):
        """Ensure that node dependencies are installed.

        If BrowserBatteries is installed, does nothing.
        """
        if self.__class__._node_dependencies_checked:
            return
        if batteries_grpc_server() is not None:
            logger.trace(
                "Running gRPC server from BrowserBatteries, no need to check node"
            )
            self.__class__._node_dependencies_checked = True
            return

        # If an external Playwright process is configured, this Python process
        # acts only as a gRPC client and does not need to execute local `node`.
        configured_port = getattr(self, "port", None)
        if configured_port or os.environ.get("ROBOT_FRAMEWORK_BROWSER_NODE_PORT"):
            logger.trace(
                "Using external Playwright process, skipping local node dependency check"
            )
            return

        node_check_error: (
            CalledProcessError | FileNotFoundError | PermissionError | None
        ) = None
        node_check_attempts = 3 if platform.system() == "Darwin" else 1
        for attempt in range(node_check_attempts):
            try:
                run(["node", "-v"], stdout=DEVNULL, check=True)
                node_check_error = None
                break
            except (CalledProcessError, FileNotFoundError, PermissionError) as err:
                node_check_error = err
                if attempt < node_check_attempts - 1:
                    time.sleep(0.2)

        if node_check_error is not None:
            raise RuntimeError(
                "Couldn't execute node. Please ensure you have node.js installed and in PATH. "
                "See https://nodejs.org/ for instructions. "
                f"Original error is {node_check_error}"
            )

        # This second application of .parent is necessary to find out that a developer setup has node_modules correctly
        project_folder = self._rfbrowser_dir.parent
        if any(
            [
                (project_folder / "node_modules").is_dir(),
                (self._browser_wrapper_dir / "node_modules").is_dir(),
            ]
        ):
            self.__class__._node_dependencies_checked = True
            return

        raise RuntimeError(
            "\n#############################################################"
            "\n#                                                           #"  # noqa: RUF001
            "\n#  RF-Browser dependencies not found in installation path!  #"  # noqa: RUF001
            "\n#           Run `rfbrowser init` to install.                #"  # noqa: RUF001
            "\n#                                                           #"  # noqa: RUF001
            "\n#############################################################"
            f"\nInstallation path: {self._browser_wrapper_dir}"
        )

    def _get_logfile(self) -> TextIO:
        if isinstance(self.playwright_log, Path):
            self.playwright_log.parent.mkdir(parents=True, exist_ok=True)
            return self.playwright_log.open("w", encoding="utf-8")
        if self.playwright_log is None:
            return Path(os.devnull).open("w", encoding="utf-8")
        return self.playwright_log

    def start_playwright(self) -> Popen | None:
        env_node_port = os.environ.get("ROBOT_FRAMEWORK_BROWSER_NODE_PORT")
        existing_port = self.port or env_node_port
        if existing_port is not None:
            self.port = existing_port
            if self.host is None:
                self.host = "127.0.0.1"
            if env_node_port is None:
                logger.trace(
                    f"Using previously saved or imported port {existing_port}, skipping Browser process start"
                )
            else:
                logger.trace(
                    f"ROBOT_FRAMEWORK_BROWSER_NODE_PORT {existing_port} defined in env, skipping Browser process start"
                )
            return None
        host = str(self.host) if self.host is not None else "127.0.0.1"
        port = str(find_free_port())
        self.host = host
        self.port = port
        start_grpc_server = batteries_grpc_server()
        if start_grpc_server is None:
            return self._start_playwright_from_node(self._get_logfile(), host, port)
        ensure_playwright_browsers_path()

        return start_grpc_server(
            self._get_logfile(),
            host,
            port,
            self.enable_playwright_debug,
            coverage_output=self.browser_output,
        )

    def _start_playwright_from_node(
        self, logfile: TextIO, host: str, port: str
    ) -> Popen:
        """Start Playwright from nodejs wrapper, on the user's own NodeJS."""
        return spawn_wrapper_process(
            node_executable="node",
            script=self._browser_wrapper_dir / "index.js",
            cwd=self._browser_wrapper_dir,
            logfile=logfile,
            host=host,
            port=port,
            enable_playwright_debug=self.enable_playwright_debug,
            coverage_output=self.browser_output,
        )

    def wait_until_server_up(self, process: Popen | None = None):
        """Wait until the Playwright process answers on ``host:port``.

        ``process`` is the one this library started, if it started one. Another
        process can take the port between choosing it and the start, and then
        answers in its place while this one exits, with the wrapper's port taken
        exit code. Either is reported as a `PortTakenError`, so the start is
        retried on a fresh port.
        """
        for _ in range(150):  # About 15 seconds
            if process is not None and process.poll() is not None:
                if process.returncode == PORT_TAKEN_EXIT_CODE:
                    raise PortTakenError(
                        f"Port {self.port} was taken before Playwright process "
                        f"{process.pid} could listen on it."
                    )
                raise RuntimeError(
                    f"Playwright process exited with code {process.returncode} "
                    f"before it answered at {self.host}:{self.port}."
                )
            logger.debug(
                f"Waiting for Playwright server at {self.host}:{self.port} to start..."
            )
            with grpc.insecure_channel(
                f"{self.host}:{self.port}", options=grpc_channel_options(self.host)
            ) as channel:
                try:
                    stub = playwright_pb2_grpc.PlaywrightStub(channel)
                    response = stub.Health(Request().Empty())
                    logger.trace(
                        f"Connected to the playwright process at {self.host}:{self.port}: {response}"
                    )
                    served_by = _health_pid(response)
                    if (
                        process is not None
                        and served_by is not None
                        and served_by != process.pid
                    ):
                        raise PortTakenError(
                            f"Port {self.port} is served by Playwright process "
                            f"{served_by}, not by process {process.pid} started here."
                        )
                except grpc.RpcError as err:
                    logger.debug(err)
                    time.sleep(0.1)
                else:
                    return
        raise RuntimeError(
            f"Could not connect to the playwright process at {self.host}:{self.port}."
        )

    @cached_property
    def _channel(self):
        return grpc.insecure_channel(
            f"{self.host}:{self.port}", options=grpc_channel_options(self.host)
        )

    @cached_property
    def _stub(self):
        stub = playwright_pb2_grpc.PlaywrightStub(self._channel)
        with contextlib.suppress(grpc.RpcError):
            stub.SetRFContext(Request().RFContext(**self.rf_context))
        return stub

    @contextlib.contextmanager
    def grpc_channel(self, original_error=False):
        """Yields a PlayWrightstub on a newly initialized channel

        Acts as a context manager, so channel is closed automatically when control returns.
        """
        playwright_process = self._playwright_process
        if playwright_process:
            returncode = playwright_process.poll()
            if returncode is not None:
                raise ConnectionError(
                    f"Playwright process has been terminated with code {returncode}"
                )
        try:
            yield self._stub
        except grpc.RpcError as error:
            _log_load_report(error)
            if original_error:
                raise
            raise AssertionError(error.details()) from error
        except Exception as error:
            logger.debug(f"Unknown error received: {error}")
            raise AssertionError(str(error)) from error

    def close(self):
        if self._auto_closing_level == AutoClosingLevel.KEEP:
            logger.debug(
                "Not closing browsers, contexts and pages. Also leaving node process running. "
                "Remember to remove manually all process left running."
            )
            return
        logger.trace("Closing all open browsers, contexts and pages in Playwright")
        try:
            with self.grpc_channel() as stub:
                response = stub.CloseAllBrowsers(Request().Empty())
                logger.debug(response.log)
            self._channel.close()
        except Exception as exc:
            logger.debug(f"Failed to close browsers: {exc}")
        try:
            with self.grpc_channel() as stub:
                response = stub.CloseBrowserServer(Request().ConnectBrowser(url="ALL"))
                logger.debug(response.log)
        except Exception as exc:
            logger.debug(f"Failed to close browser servers: {exc}")
        # Access (possibly) cached property without actually invoking it
        playwright_process = self.__dict__.get("_playwright_process")
        if playwright_process:
            logger.trace("Closing Playwright process tree")
            if (
                os.environ.get("ROBOT_FRAMEWORK_BROWSER_NODE_COVERAGE") == "1"
                and sys.platform != "win32"
            ):
                logger.info("Coverage mode: sending SIGTERM for graceful shutdown")
                try:
                    playwright_process.send_signal(signal.SIGTERM)
                    playwright_process.wait(timeout=10)
                    logger.info("Playwright process exited gracefully")
                except Exception as exc:
                    logger.debug(
                        f"Graceful shutdown failed, falling back to kill: {exc}"
                    )
                else:
                    return
            close_process_tree(playwright_process)
        else:
            logger.trace("Disconnected from external Playwright process")
