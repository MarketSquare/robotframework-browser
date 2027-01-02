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
import base64
import json
import sys
import uuid
from collections.abc import Iterable
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, cast

from robot.libraries.BuiltIn import BuiltIn, RobotNotRunningError
from robot.utils import get_link_path

from ..base import LibraryComponent
from ..generated.playwright_pb2 import Request
from ..utils import (
    BoundingBox,
    ContextOrPage,
    HighlightMode,
    HttpCredentials,
    PageLoadStates,
    Permission,
    Scale,
    Scope,
    ScreenshotFileTypes,
    ScreenshotReturnType,
    keyword,
    logger,
)
from ..utils.data_types import HighLightElement
from ..utils.logger import LOGLEVEL
from ..utils.types import Secret

if TYPE_CHECKING:
    from typing import Any  # noqa: F401


class Control(LibraryComponent):
    """Keywords to do things on the current browser page and modify the page"""

    @keyword(tags=("Setter", "BrowserControl"))
    def go_forward(
        self,
        *,
        timeout: timedelta | None = None,
        wait_until: PageLoadStates = PageLoadStates.load,
    ):
        """Navigates to the next page in history.

        *Arguments:*
          - ``timeout``: Time to wait for the navigation. Defaults to the navigation
                timeout, falling back to the Browser timeout.
          - ``wait_until``: When to consider the navigation succeeded, defaults to
                ``load``. See `PageLoadStates` for the events: ``domcontentloaded``,
                ``load``, ``networkidle`` or ``commit``.

        If the wait times out, the page's load report is logged: whether its
        navigation committed, how far the document got and which requests
        were still open.

        Example:
        | `Go Forward`    wait_until=networkidle

        [https://forum.robotframework.org/t//4290|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.GoForward(self._navigation_options(timeout, wait_until))
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl"))
    def go_back(
        self,
        *,
        timeout: timedelta | None = None,
        wait_until: PageLoadStates = PageLoadStates.load,
    ):
        """Navigates to the previous page in history.

        *Arguments:*
          - ``timeout``: Time to wait for the navigation. Defaults to the navigation
                timeout, falling back to the Browser timeout.
          - ``wait_until``: When to consider the navigation succeeded, defaults to
                ``load``. See `PageLoadStates` for the events: ``domcontentloaded``,
                ``load``, ``networkidle`` or ``commit``.

        If the wait times out, the page's load report is logged: whether its
        navigation committed, how far the document got and which requests
        were still open.

        Example:
        | `Go To`    ${DEEP_LINK}
        | `Go Back`    timeout=30s    wait_until=domcontentloaded
        | `Get Url`    ==    ${START_URL}

        [https://forum.robotframework.org/t//4289|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.GoBack(self._navigation_options(timeout, wait_until))
            logger.info(response.log)

    def _navigation_options(
        self, timeout: timedelta | None, wait_until: PageLoadStates
    ) -> Request.NavigationOptions:
        return Request.NavigationOptions(
            timeout=self.get_navigation_timeout(timeout), waitUntil=wait_until.name
        )

    @keyword(tags=("Setter", "BrowserControl"))
    def go_to(
        self,
        url: str,
        timeout: timedelta | None = None,
        wait_until: PageLoadStates = PageLoadStates.load,
        *,
        referer: str | None = None,
    ):
        """Navigates to the given ``url``.

        *Arguments:*
          - ``url``: URL to be navigated to.
          - ``timeout``: Time to wait for the page to load. Defaults to the navigation
                timeout, falling back to the Browser timeout.
          - ``wait_until``: When to consider the operation succeeded, defaults to
                ``load``. The event can be either: ``domcontentloaded`` - consider the
                operation to be finished when the DOMContentLoaded event is fired.
                ``load`` - consider the operation to be finished when the load event is
                fired. ``networkidle`` - consider the operation to be finished when
                there are no network connections for at least 500 ms. ``commit`` -
                consider the operation to be finished when the network response is
                received and the document started loading.
          - ``referer``: Value of the ``Referer`` header sent with this one navigation
                request. Has no effect when the context or page already sets ``Referer``
                with ``extraHTTPHeaders`` in `New Context` or with `Set Extra HTTP Headers`;
                that value is sent then.


        Returns the HTTP status code of the navigation request as an integer, or 0 if no response was received.

        If the wait times out, the page's load report is logged: whether its
        navigation committed, how far the document got and which requests
        were still open.

        Example:
        | `Go To`    ${LANDING_PAGE}    referer=https://partner.example.com/campaign
        | `Get Text`    id=referer    ==    https://partner.example.com/campaign

        [https://forum.robotframework.org/t//4291|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.GoTo(
                Request().UrlOptions(
                    url=Request().Url(
                        url=url,
                        defaultTimeout=int(self.get_navigation_timeout(timeout)),
                    ),
                    waitUntil=wait_until.name,
                    referer=referer,
                )
            )
            logger.info(response.log)
            if response.body:
                return int(response.body)
            return 0

    def _get_screenshot_path(self, filename: str, fileType: str) -> Path:
        if Path(filename).is_absolute():
            directory = Path(filename).parent
            filename = Path(filename).stem
        else:
            directory = self.screenshots_output
        directory.mkdir(parents=True, exist_ok=True)
        if "{index}" not in filename:
            return directory / filename
        index = 0
        while index < sys.maxsize:
            index += 1
            indexed = self._format_path(filename, index)
            path = directory / indexed
            if not path.with_suffix(f".{fileType}").is_file():
                return path
        raise RuntimeError("Could not find a unique filename for the screenshot.")

    def _format_path(self, file_path: str, index: int) -> str:
        return file_path.format(index=index)

    old_take_screenshot_args: ClassVar[dict] = {
        "fullPage": bool,
        "fileType": ScreenshotFileTypes,
        "quality": int | None,
        "timeout": timedelta | None,
        "crop": BoundingBox | None,
        "disableAnimations": bool,
        "mask": list[str] | str,
        "omitBackground": bool,
    }

    @keyword(tags=("PageContent",))
    def take_screenshot(
        self,
        filename: str | None = "robotframework-browser-screenshot-{index}",
        selector: str | None = None,
        *,
        crop: BoundingBox | None = None,
        disableAnimations: bool = False,
        fileType: ScreenshotFileTypes = ScreenshotFileTypes.png,
        fullPage: bool = False,
        highlight_selector: str | None = None,
        log_screenshot: bool = True,
        mask: list[str] | str = "",
        maskColor: str | None = None,
        omitBackground: bool = False,
        quality: int | None = None,
        scale: Scale | None = None,
        return_as: ScreenshotReturnType = ScreenshotReturnType.path_string,
        timeout: timedelta | None = None,
    ) -> str | bytes | Path | None:
        """Takes a screenshot of the current window or element and saves it to disk.

        *Arguments:*
          - ``filename``: Filename into which to save. The file will be saved into the
                Robot Framework ${OUTPUTDIR}/browser/screenshot directory by default,
                but it can be overwritten by providing a custom path or filename. String
                ``{index}`` in the filename will be replaced with a rolling number. Use
                this to not overwrite filenames. If filename equals to UUID (case
                insensitive), then the filename is created by Python uuid;
                https://docs.python.org/3/library/uuid.html. If filename equals to EMBED
                (case insensitive) or ${NONE}, then the screenshot is embedded as a
                Base64 image into the log.html. The image is saved temporarily to the
                disk and a warning is displayed if removing the temporary file fails.
                The ${OUTPUTDIR}/browser/screenshot directory is removed at the first
                suite startup.
          - ``selector``: Take a screenshot of the element matched by selector. See the
                `Finding elements` section for details about the selectors. If not
                provided, take a screenshot of the current viewport.
          - ``crop``: Crops the taken screenshot to the given box. It takes the same
                dictionary as returned from `Get BoundingBox`. Cropping only works on a
                page screenshot, so when no selector is given.
          - ``disableAnimations``: When set to ``True``, stops CSS animations, CSS
                transitions and Web Animations. Animations get different treatment
                depending on their duration:  - finite animations are fast-forwarded to
                completion, so they'll fire the transitionend event.  - infinite
                animations are cancelled to initial state, and then played over after
                the screenshot.
          - ``fileType``: ``png`` or ``jpeg``. Specifies the screenshot type, defaults
                to ``png``.
          - ``fullPage``: When ``True``, takes a screenshot of the full scrollable page,
                instead of the currently visible viewport. Defaults to ``False``.
          - ``highlight_selector``: Highlights elements while taking the screenshot.
                Highlight method is ``playwright``. This highlighting also automatically
                happens if the Robot Framework variable
                ``${ROBOT_FRAMEWORK_BROWSER_FAILING_SELECTOR}`` is set to a selector
                string and is available on page. This is the case if
                ``highlight_on_failure`` has been set to ``True`` when importing Browser
                library.
          - ``log_screenshot``: When set to ``False`` the screenshot is taken but not
                logged into log.html.
          - ``mask``: Specify selectors that should be masked when the screenshot is
                taken. Masked elements will be overlaid with a pink box ``#FF00FF`` that
                completely covers their bounding box. The argument can take a single
                selector string or a list of selector strings if multiple different
                elements should be masked.
          - ``maskColor``: Specify the color of the overlay box for masked elements, in
                CSS color format. Default color is pink #FF00FF.
          - ``omitBackground``: Hides the default white background and allows capturing
                screenshots with transparency. Not applicable to jpeg images.
          - ``quality``: The quality of the image, between 0-100. Not applicable to png
                images.
          - ``scale``: ``css`` or ``device``. ``css`` will reduce the image size and
                ``device`` keeps the image in its original size. Defaults to ``device``.
          - ``return_as``: Defines what this keyword returns. Possible values are
                documented in `ScreenshotReturnType`. It can be either a path to the
                screenshot file as string or Path object, or the image data as bytes or
                base64 encoded string. When the screenshot is embedded into the log,
                ``path_string`` returns the string ``EMBED``.
          - ``timeout``: Maximum time how long taking the screenshot can last, defaults
                to the library timeout. Supports Robot Framework time format, like 10s
                or 1 min, pass 0 to disable the timeout. The default value can be
                changed by using the `Set Browser Timeout` keyword.

        Keyword uses strict mode if selector is defined. See `Finding elements` for more details
        about strict mode.

        Example
        | `Take Screenshot`                                 # Takes screenshot from page with default filename
        | `Take Screenshot`   selector=id=username_field    # Captures element in image
        | # Takes screenshot with jpeg extension, defines image quality and timeout how long taking screenshot should last
        | `Take Screenshot`   fullPage=True    fileType=jpeg    quality=50    timeout=10s
        | `Take Screenshot`   EMBED                         # Screenshot is embedded as Base64 image to the log.html.
        | `Take Screenshot`   UUID                          # Takes screenshot from page with filename generated by: https://docs.python.org/3/library/uuid.html.

        [https://forum.robotframework.org/t//4337|Comment >>]
        """
        if filename is None or self._is_embed(filename) or self._is_uuid(filename):
            file_name = uuid.uuid4().hex
        else:
            file_name = filename
        with self._highlighting(highlight_selector):
            string_path_no_extension = str(
                self._get_screenshot_path(file_name, fileType.name)
            )
            with self.playwright.grpc_channel() as stub:
                options = self._create_screenshot_options(
                    crop,
                    disableAnimations,
                    fileType,
                    fullPage,
                    omitBackground,
                    quality,
                    string_path_no_extension,
                    timeout,
                    maskColor,
                    scale,
                )
                response = stub.TakeScreenshot(
                    Request().ScreenshotOptions(
                        selector=self.resolve_selector(selector) or "",
                        mask=json.dumps(self._get_mask_selectors(mask)),
                        options=json.dumps(options),
                        strict=self.strict_mode,
                    )
                )
            logger.debug(response.log)
            screenshot_path_str = response.body
            screenshot_path = Path(screenshot_path_str)
            if (log_screenshot and self._is_embed(filename)) or return_as in (
                ScreenshotReturnType.bytes,
                ScreenshotReturnType.base64,
            ):
                screenshot_bytes = screenshot_path.read_bytes()
                base64_screenshot = base64.b64encode(screenshot_bytes)
                if log_screenshot and self._is_embed(filename):
                    logger.debug("Embedding image to log.html.")
                    self._embed_to_log(base64_screenshot)

            if log_screenshot and not self._is_embed(filename):
                self._log_image_link(screenshot_path_str)

            self._unlink_screenshot(
                log_screenshot, filename, return_as, screenshot_path
            )
            if return_as is ScreenshotReturnType.path_string:
                return "EMBED" if self._is_embed(filename) else screenshot_path_str
            if return_as is ScreenshotReturnType.path:
                return screenshot_path
            if return_as is ScreenshotReturnType.bytes:
                return screenshot_bytes
            if return_as is ScreenshotReturnType.base64:
                return base64_screenshot.decode()
            return None

    @contextmanager
    def _highlighting(self, highlight_selector: str | None):
        """Context manager to temporarily set the log level."""
        try:
            failing_selector = BuiltIn().get_variable_value(
                "${ROBOT_FRAMEWORK_BROWSER_FAILING_SELECTOR}", None
            )
        except RobotNotRunningError:
            logger.info(
                "Cannot access execution context — selector highlighting skipped"
            )
            failing_selector = None
        if highlight_selector or failing_selector:
            if failing_selector:
                logger.info(f"Highlighting failing selector: {failing_selector}")
            self.library.highlight_elements(
                highlight_selector or failing_selector,
                duration=timedelta(seconds=0),
                mode=HighlightMode.playwright,
            )
        try:
            yield
        finally:
            if highlight_selector or failing_selector:
                self.library.highlight_elements(
                    "",
                    duration=timedelta(seconds=0),
                    mode=HighlightMode.playwright,
                )

    def _create_screenshot_options(  # ruff: ignore[PLR0917]
        self,
        crop,
        disableAnimations,
        fileType,
        fullPage,
        omitBackground,
        quality,
        string_path_no_extension,
        timeout,
        maskColor,
        scale,
    ):
        options = {
            "path": f"{string_path_no_extension}.{fileType.name}",
            "fileType": fileType.name,
            "fullPage": fullPage,
            "timeout": int(self.get_timeout(timeout)),
            "omitBackground": omitBackground,
        }
        if quality is not None:
            options["quality"] = max(min(100, quality), 0)
        if disableAnimations:
            options["animations"] = "disabled"
        if crop:
            options["clip"] = crop
        if maskColor:
            options["maskColor"] = maskColor
        if scale:
            options["scale"] = scale.name
        return options

    def _get_mask_selectors(self, mask):
        if mask:
            mask_selectors: list[str] | None
            if isinstance(mask, str):
                mask_selectors = [self.resolve_selector(mask)]
            elif isinstance(mask, Iterable):
                mask_selectors = [self.resolve_selector(str(s)) for s in mask]
            else:
                raise ValueError(
                    f"'mask' argument is neither string nor list of string. It is {type(mask)}"
                )
        else:
            mask_selectors = None
        return mask_selectors

    def _unlink_screenshot(self, log_screenshot, filename, return_as, screenshot_path):
        if (
            filename is None
            or self._is_embed(filename)
            or (
                return_as in (ScreenshotReturnType.bytes, ScreenshotReturnType.base64)
                and not log_screenshot
            )
        ):
            try:
                screenshot_path.unlink()
            except Exception:
                logger.trace(f"Could not delete screenshot '{screenshot_path}'.")

    def _log_image_link(self, file_path: str) -> None:
        relative_path = get_link_path(file_path, self.outputdir)
        logger.info(
            '</td></tr><tr><td colspan="3">'
            f'<a href="{relative_path}" target="_blank">'
            f'<img src="{relative_path}" style="max-width:800px;max-height:800px;"/></a>',
            html=True,
        )

    @staticmethod
    def _embed_to_log(base64_screenshot: bytes) -> str:
        # log statement is copied from:
        # https://github.com/robotframework/SeleniumLibrary/blob/master/src/SeleniumLibrary/keywords/screenshot.py
        # class seleniumlibrary-screenshot enables Jira Xray support
        # See https://github.com/MarketSquare/robotframework-browser/issues/3487 for details
        logger.info(
            '</td></tr><tr><td colspan="3">'
            '<img alt="screenshot" class="robot-seleniumlibrary-screenshot" '
            'style="max-width:900px;max-height:900px;" '
            f'src="data:image/png;base64,{base64_screenshot.decode()}"/>',
            html=True,
        )
        return "EMBED"

    def _is_embed(self, filename: str | None) -> bool:
        return filename is None or filename.upper() == "EMBED"

    def _is_uuid(self, filename: str | None) -> bool:
        if filename is None:
            return False
        return filename.upper() == "UUID"

    @keyword(tags=("Setter", "Config"))
    def set_browser_timeout(
        self, timeout: timedelta, scope: Scope = Scope.Suite
    ) -> str:
        """Sets the timeout used by most input and getter keywords.

        *Arguments:*
          - ``timeout``: The timeout is set for the current Playwright context and for
                new contexts. Supports Robot Framework
                [https://robotframework.org/robotframework/latest/RobotFrameworkUserGuide.html#time-format | time format].
          - ``scope``: Scope defines the live time of that setting. Available values are
                ``Global``, ``Suite`` or ``Test`` / ``Task``. See `Scope Setting` for
                more details.

        Returns the previous value of the timeout.

        Example:
        | ${old_timeout} =    `Set Browser Timeout`    1m 30 seconds
        | Click     //button
        | `Set Browser Timeout`    ${old_timeout}

        `Close Browser` and `Close Context` are not shortened by this setting;
        they always get at least 20 seconds.

        [https://forum.robotframework.org/t//4328|Comment >>]
        """
        old_timeout = self.millisecs_to_timestr(self.timeout)
        self.timeout_stack.set(self.convert_timeout(timeout), scope)
        return old_timeout

    @keyword(tags=("Setter", "Config"))
    def set_navigation_timeout(
        self, timeout: timedelta | None, scope: Scope = Scope.Suite
    ) -> str | None:
        """Sets the default timeout for navigation and page load waits.

        *Arguments:*
          - ``timeout``: A Robot Framework time string. Zero disables the deadline.
                Pass ``${None}`` to use the keyword's default, usually the Browser timeout.
                An explicit keyword timeout takes precedence.
          - ``scope``: Lifetime of the setting. See `Scope Setting`. Defaults to Suite.

        Returns the previous configured timeout as a time string, or ``${None}`` when unset.

        Example:
        | ${old} =    `Set Navigation Timeout`    30 seconds    Test
        | `Go To`    ${url}
        | `Set Navigation Timeout`    ${old}    Test
        """
        previous = self.navigation_timeout_stack.set(
            self.convert_timeout(timeout) if timeout is not None else None, scope
        )
        return self.millisecs_to_timestr(previous) if previous is not None else None

    def set_playwright_timeout(self, timeout, loglevel: LOGLEVEL = "INFO"):
        try:
            with self.playwright.grpc_channel() as stub:
                response = stub.SetTimeout(Request().Timeout(timeout=timeout))
                logger.write(response.log, loglevel)
        except Exception as error:  # Suppress  all errors
            if "No Browser is open" in str(error):
                logger.trace(f"Suppress error {error} when setting timeout.")
            else:
                raise

    @keyword(tags=("Setter", "Config"))
    def set_retry_assertions_for(
        self, timeout: timedelta, scope: Scope = Scope.Suite
    ) -> str:
        """Sets the timeout used in retrying assertions when they fail.

        *Arguments:*
          - ``timeout``: Assertion retry timeout will determine how long Browser library
                will retry an assertion to be true.
          - ``scope``: Scope defines the live time of that setting. Available values are
                ``Global``, ``Suite`` or ``Test`` / ``Task``. See `Scope Setting` for
                more details.

        The other keyword `Set Browser Timeout` controls how long Playwright
        will wait on the node side for elements to fulfill the
        requirements of the specific keyword.

        Returns the previous value of the assertion retry timeout.

        Example:
        | `Set Browser Timeout`    10 seconds
        | ${old} =    `Set Retry Assertions For`    30s
        | `Get Title`    ==    Login Page
        | `Set Retry Assertions For`    ${old}

        The example waits 10 seconds in Playwright to get the page title and the library
        will retry for 30 seconds to make sure that the title is correct.

        [https://forum.robotframework.org/t//4331|Comment >>]
        """
        old_retry_assertions_for = self.millisecs_to_timestr(self.retry_assertions_for)
        self.retry_assertions_for_stack.set(self.convert_timeout(timeout), scope)
        return old_retry_assertions_for

    @keyword(tags=("Setter", "Config"))
    def set_selector_prefix(
        self, prefix: str | None, scope: Scope = Scope.Suite
    ) -> str:
        """Sets the prefix for all selectors in the given scope.

        *Arguments:*
          - ``prefix``: Prefix for all selectors. Prefix and selector will be separated
                by a single space. Use ``${None}`` or ``${EMPTY}`` to disable the
                prefix.
          - ``scope``: Scope defines the live time of that setting. Available values are
                ``Global``, ``Suite`` or ``Test`` / ``Task``. See `Scope Setting` for
                more details.

        Returns the previous value of the prefix.

        Example:
        | ${old} =    `Set Selector Prefix`    iframe#embedded_page >>>
        | `Click`    button#login_btn       # Clicks on button inside iframe with the selector ``iframe#embedded_page >>> button#login_btn``
        | `Set Selector Prefix`    ${old}

        Example will click on button with id ``login_btn`` inside iframe with id ``embedded_page``.
        The resulting selector will be ``iframe#embedded_page >>> button#login_btn``.

        The effect of this prefix can be disabled by prefixing any selector with ``!prefix ``, with a trailing space,
        for single keyword calls, i.e. ``!prefix id=btn_outside_a_frame``

        `Get Element`, `Get Elements`, `Get Element By` and `Get Element By Role`
        automatically prefix the returned selector with ``!prefix `` so that it is possible to use
        them directly without setting the prefix to ``${None}`` before usage.

        [https://forum.robotframework.org/t//4741|Comment >>]
        """
        old_prefix = self.selector_prefix
        self.selector_prefix_stack.set(prefix or "", scope)
        return old_prefix

    @keyword(tags=("Setter", "Config"))
    def set_highlight_on_failure(
        self, highlight: bool = True, scope: Scope = Scope.Suite
    ) -> bool:
        """Controls if the element is highlighted on failure.

        *Arguments:*
          - ``highlight``: If ``True``, the element is highlighted when a screenshot is
                taken on failure. If ``False``, the element is not highlighted in the
                screenshot.
          - ``scope``: Scope defines the live time of that setting. Available values are
                ``Global``, ``Suite`` or ``Test`` / ``Task``. See `Scope Setting` for
                more details.

        Returns the previous value of the setting.

        Example:
        | `Set Highlight On Failure`    True

        [https://forum.robotframework.org/t//4740|Comment >>] #TODO add real link
        """
        old_highlight_on_failure = self.highlight_on_failure
        self.highlight_on_failure_stack.set(highlight, scope)
        return old_highlight_on_failure

    @keyword(tags=("Setter", "Config"))
    def show_keyword_banner(
        self, show: bool = True, style: str = "", scope: Scope = Scope.Suite
    ) -> dict[str, bool | str | None]:
        """Controls if the keyword banner is shown on page or not.

        The keyword call banner is a CSS overlay that shows the currently executed keyword directly on the page,
        centered at its bottom. This is useful for debugging and for showing the test execution on video recordings.
        By default, the banner is not shown on the page except when running in presenter mode.

        The banner can also be controlled by an import setting of the Browser library. (see `Importing` section)

        *Arguments:*
          - ``show``: If ``True``, the banner is shown on the page. If ``False``, the
                banner is not shown on the page. If ``${None}``, the banner is shown on
                the page only when running in presenter mode.
          - ``style``: Additional CSS styles to be applied to the banner. These styles
                may override the existing ones for the banner.
          - ``scope``: Scope defines the live time of that setting. Available values are
                ``Global``, ``Suite`` or ``Test`` / ``Task``. See `Scope Setting` for
                more details.

        Returns the previous settings as a dictionary with the keys ``show`` and ``style``.

        Example:
        | Show Keyword Banner     True    top: 5px; bottom: auto; left: 5px; right: auto; background-color: #00909077; font-size: 9px; color: black;   # Show banner on top left corner with custom styles
        | Show Keyword Banner     False   # Hide banner

        [https://forum.robotframework.org/t//4716|Comment >>]
        """
        original_state = self.show_keyword_call_banner
        original_style = self.keyword_call_banner_add_style
        self.show_keyword_call_banner_stack.set(show, scope)
        self.keyword_call_banner_add_style_stack.set(style, scope)
        if not show:
            self.library._keyword_call.set_banner()
        return {"show": original_state, "style": original_style}

    @keyword(tags=("Setter", "BrowserControl"))
    def set_viewport_size(self, width: int, height: int):
        """Sets the current page's viewport size to the specified dimensions.

        In the case of multiple pages in a single browser,
        each page can have its own viewport size. However,
        `New Context` allows setting the viewport size (and more) for all
        later opened pages in the context at once.

        `Set Viewport Size` will resize the page.
        A lot of websites don't expect phones to change size,
        so you should set the viewport size with `New Context`
        before opening the page itself.

        *Arguments:*
          - ``width``: Sets the width in pixels.
          - ``height``: Sets the height in pixels.

        [https://forum.robotframework.org/t//4333|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.SetViewportSize(
                Request().Viewport(height=height, width=width)
            )
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl", "HTTP"))
    def set_offline(self, offline: bool = True):
        """Toggles the current context's offline emulation.

        *Arguments:*
          - ``offline``: Toggles the offline mode. Set to ``False`` to switch back to
                online mode. Defaults to ``True``.

        [https://forum.robotframework.org/t//4330|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.SetOffline(Request().Bool(value=offline))
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl"))
    def set_geolocation(
        self, latitude: float, longitude: float, accuracy: float | None = None
    ):
        """Updates the current context's geolocation.

        Latitude can be between -90 and 90 and longitude can be between -180 and 180.
        The accuracy of the location must be a non-negative number and defaults to 0. When
        creating the context, grant the ``geolocation`` permission so that pages can read the geolocation.

        *Arguments:*
          - ``latitude``: Latitude between -90 and 90.
          - ``longitude``: Longitude between -180 and 180.
          - ``accuracy``: Non-negative accuracy value. Defaults to 0.

        Example:
        | ${permissions} =    Create List    geolocation
        | `New Context`    permissions=${permissions}
        | `Set Geolocation`    60.173708    24.982263    3    # Points to Korkeasaari in Helsinki.

        [https://forum.robotframework.org/t//4329|Comment >>]
        """
        geolocation_dict = {"latitude": latitude, "longitude": longitude}
        if accuracy:
            geolocation_dict["accuracy"] = accuracy
        geolocation = json.dumps(geolocation_dict)
        logger.info(geolocation)
        with self.playwright.grpc_channel() as stub:
            response = stub.SetGeolocation(Request().Json(body=geolocation))
            logger.info(response.log)

    @keyword(name="Set Extra HTTP Headers", tags=("Setter", "BrowserControl", "HTTP"))
    def set_extra_http_headers(
        self,
        *,
        on: ContextOrPage = ContextOrPage.Context,
        **headers: str | Secret,
    ):
        """Sets the extra HTTP headers that every request of the active context or page sends.

        *Arguments:*
          - ``headers``: The headers, as free named arguments ``name=value``. A value is a
                string or a Robot Framework ``Secret``. An empty string is sent as an empty
                header. No headers clears them. A header named ``on`` cannot be set, because
                ``on=`` is the argument below.
          - ``on``: Where the headers are set, see `ContextOrPage`. ``Context`` (default)
                for every page of the active context, also pages opened later, ``Page`` for the
                active page only. Fails when no context or page is open.

        The given headers replace all extra headers of the context or page, also those given as
        ``extraHTTPHeaders`` to `New Context`. To keep a header, pass it again. Page headers
        are sent on top of the context headers; for the same name the page header wins.

        The keyword logs only the header names. A string value still shows in the keyword's
        arguments in the Robot Framework log; give a token as ``Secret`` to keep it out. The
        ``$variable`` syntax of `Set HTTP Credentials` is not resolved here: ``$token`` is
        sent as it is. With ``enable_playwright_debug`` in the library import, the values are
        visible as plain text in the Playwright debug log.

        An ``Authorization`` header goes to every origin the page calls, third-party origins
        included. For HTTP Basic authentication `Set HTTP Credentials` with an ``origin`` is
        safer. In Playwright the headers also reach WebSocket handshakes in Chromium 151+
        and WebKit; Firefox does not send them for a WebSocket opened inside a Worker.

        Example:
        | `New Context`    extraHTTPHeaders={'X-Tenant': 'a'}
        | `New Page`    ${URL}/login
        | VAR    ${token: Secret} =    %{API_AUTHORIZATION}    # e.g. "Bearer abc123"
        | `Set Extra HTTP Headers`    X-Tenant=a    Authorization=${token}    # X-Tenant passed again to keep it
        | `Set Extra HTTP Headers`    X-Experiment=variant-b    on=Page
        | `Set Extra HTTP Headers`    # clears the context headers
        """
        resolved = {
            name: value.value if isinstance(value, Secret) else value
            for name, value in headers.items()
        }
        request = Request().ExtraHttpHeaders(headers=resolved)
        with self.playwright.grpc_channel() as stub:
            if on == ContextOrPage.Page:
                response = stub.SetPageExtraHttpHeaders(request)
            else:
                response = stub.SetContextExtraHttpHeaders(request)
            logger.info(response.log)

    @keyword(name="Set HTTP Credentials", tags=("Setter", "BrowserControl", "HTTP"))
    def set_http_credentials(self, *credentials: HttpCredentials):
        """Sets the credentials the active context sends for HTTP authentication.

        *Arguments:*
          - ``credentials``: Zero or more `HttpCredentials` dictionaries with ``username``,
                ``password`` and an optional ``origin`` (``scheme://host:port``). A credential
                with ``origin`` is sent only to that origin, one without to any origin that asks
                for authentication. For a request, the first credential whose ``origin`` matches,
                or that has none, is used. No credentials clears them.

        The given credentials replace all credentials of the active context, also those given
        as ``httpCredentials`` to `New Context`. To keep a credential, pass it again.

        As in `New Context`, ``username`` and ``password`` are given as Robot Framework
        ``Secret`` or with the ``$variable`` syntax, so their values stay out of the log. The
        keyword logs only the origins. With ``enable_playwright_debug`` in the library import,
        the values are visible as plain text in the Playwright debug log.

        Browsers may cache credentials per origin after a successful authentication, so
        changing the credentials of an origin that has already authenticated may have no
        effect. To switch users reliably, open a `New Context`.

        Example:
        | VAR    &{admin} =    username=$admin_user    password=$admin_pwd    origin=https://admin.example.com
        | VAR    &{api} =    username=$api_user    password=$api_pwd    origin=https://api.example.com
        | `New Context`
        | `Set HTTP Credentials`    ${admin}    ${api}
        | `New Page`    https://admin.example.com
        | `Set HTTP Credentials`    # clears the credentials
        """
        request = Request().HttpCredentials()
        for credential in credentials:
            resolved = cast(
                "dict[str, str]", self.resolve_secret(credential, "credentials")
            )
            request.credentials.append(
                Request().HttpCredential(
                    username=resolved["username"],
                    password=resolved["password"],
                    origin=resolved.get("origin"),
                )
            )
        with self.playwright.grpc_channel() as stub:
            response = stub.SetHttpCredentials(request)
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl"))
    def reload(
        self,
        timeout: timedelta | None = None,
        waitUntil: PageLoadStates = PageLoadStates.load,
    ):
        """Reloads current active page.

        *Arguments:*
          - ``timeout``: Maximum time for the reload to succeed. Defaults to the navigation
                timeout, falling back to the Browser timeout.
          - ``waitUntil``: When to consider the operation succeeded, defaults to
                ``load``.

        ``waitUntil`` events can be either:
        ``domcontentloaded`` - consider the operation to be finished when the DOMContentLoaded event is fired.
        ``load`` - consider the operation to be finished when the load event is fired.
        ``networkidle`` - consider the operation to be finished when there are no network connections for at least 500 ms.
        ``commit`` - consider the operation to be finished when the network response is received and the document started loading.

        If the wait times out, the page's load report is logged: whether its
        navigation committed, how far the document got and which requests
        were still open.

        [https://forum.robotframework.org/t//4317|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.Reload(self._navigation_options(timeout, waitUntil))
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl"))
    def grant_permissions(self, *permissions: Permission, origin: str | None = None):
        """Grants permissions to the current context.

        *Arguments:*
          - ``permissions``: Permissions to grant, given as separate arguments. See
                `Permission` for the available values, for example ``geolocation``,
                ``notifications``, ``camera`` or ``microphone``.
          - ``origin``: The origin to grant the permissions to, e.g.
                "https://example.com". If not given, the permissions are granted for all
                origins.

        Example:
        | `New Context`
        | `Grant Permissions`    geolocation

        [https://forum.robotframework.org/t//4292|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.GrantPermissions(
                Request().Permissions(
                    permissions=[p.value for p in permissions], origin=origin or ""
                )
            )
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl"))
    def clear_permissions(self):
        """Clears all permissions from the current context.

        [https://forum.robotframework.org/t//4236|Comment >>]
        """
        with self.playwright.grpc_channel() as stub:
            response = stub.ClearPermissions(Request().Empty())
            logger.info(response.log)

    @keyword(tags=("Setter", "BrowserControl"))
    def set_presenter_mode(
        self, mode: HighLightElement | bool
    ) -> HighLightElement | bool:
        """Sets presenter mode for element highlighting during test execution.

        Presenter mode highlights elements found by keywords, which is useful for test debugging and demonstration.
        When enabled, the element is scrolled into view and highlighted with a border for a while
        to visually show what the keyword found.

        *Arguments:*
          - ``mode``: When set to ``True``, enables presenter mode with default
                settings. When set to ``False``, disables presenter mode. Can also be a
                dictionary containing the highlighting configuration options as defined
                in `HighLightElement`. Fields which are not given use their default
                values: ``duration`` 2 seconds, ``width`` 2px, ``style`` dotted and
                ``color`` blue.

        The keyword returns the previous presenter mode value, allowing you to restore it later.

        Example:
        | ${old_mode} =    Set Presenter Mode    True
        | Click    //button                            # Element will be highlighted
        | Set Presenter Mode    ${old_mode}            # Restore previous mode
        |
        | # With custom highlighting configuration
        | VAR    &{config}
        | ...    duration=5 seconds
        | ...    width=3px
        | ...    style=dotted
        | ...    color=red
        | Set Presenter Mode    ${config}
        | Get Text    //input                          # Will use custom highlight settings
        | Set Presenter Mode    False                  # Turn off highlighting
        """
        old_mode = self.library.presenter_mode
        self.library.presenter_mode = mode
        logger.debug(f"Previous presenter mode was: {old_mode}")
        return old_mode

    def execute_npx_playwright(
        self,
        command: str,
        *args: str,
    ):
        """Executes a Playwright command with the given arguments."""
        with self.playwright.grpc_channel() as stub:
            try:
                body = json.dumps([command, *args])
                response = stub.ExecutePlaywright(Request().Json(body=body))
                logger.info(response.log)
            except Exception as error:
                logger.error(f"Error executing Playwright command: {error}")
