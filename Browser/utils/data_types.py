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
import math
import re
from collections.abc import Mapping
from datetime import timedelta
from enum import Enum, IntFlag, StrEnum, auto
from os import PathLike
from pathlib import Path
from types import UnionType
from typing import Any, Dict, TypedDict, Union  # noqa: UP035

from robot.api import TypeInfo
from robot.running.arguments.typeconverters import TypeConverter

from .types import Secret


class RobotTypeConverter(TypeConverter):
    """Resolves a converter from a raw type hint.

    The base ``TypeConverter.converter_for`` requires a ``TypeInfo``; this accepts
    a raw type hint, such as the ones ``get_keyword_types`` returns.
    """

    @classmethod
    def converter_for(cls, arg_type):
        if arg_type is None:
            return None
        return TypeConverter.converter_for(TypeInfo.from_type_hint(arg_type))


class TypedDictDummy(TypedDict):
    pass


def _is_typed_dict_type(type_hint: Any) -> bool:
    return (
        isinstance(type_hint, type)
        and hasattr(type_hint, "__required_keys__")
        and hasattr(type_hint, "__optional_keys__")
        and hasattr(type_hint, "__annotations__")
    )


def _convert_nested_typed_dict(value: Any, struct_type):
    if not isinstance(value, dict):
        raise TypeError(
            f"Value '{value}' cannot be converted to {struct_type.__name__}. Expected dictionary like object."
        )
    converted = convert_typed_dict({"value": struct_type}, {"value": value})
    return converted["value"]


def _require_conversion(value: Any, struct_type):
    if isinstance(struct_type, UnionType):
        for union_type in struct_type.__args__:
            if _is_typed_dict_type(union_type):
                if isinstance(value, dict):
                    return True
                continue
            if isinstance(value, union_type):
                return False
        return True
    if _is_typed_dict_type(struct_type):
        return True
    return not isinstance(value, struct_type)


def _do_conversion(value: Any, struct_type):
    if isinstance(struct_type, UnionType):
        for union_type in struct_type.__args__:
            try:
                if _is_typed_dict_type(union_type):
                    return _convert_nested_typed_dict(value, union_type)
                return union_type(value)
            except (ValueError, TypeError):
                continue
        raise TypeError(
            f"Cannot convert value '{value}' to any of the types in {struct_type}."
        )
    if _is_typed_dict_type(struct_type):
        return _convert_nested_typed_dict(value, struct_type)
    return struct_type(value)


def _handel_conversion(  # ruff: ignore[PLR0917]
    typed_dict, lower_case_dict, struct, req_key, arg_name, arg_type, raise_error=True
):
    if req_key.lower() not in lower_case_dict:
        if raise_error:
            raise RuntimeError(
                f"`{lower_case_dict}` cannot be converted to {arg_type.__name__} for argument '{arg_name}'."
                f"\nThe required key '{req_key}' in not set in given value."
                f"\nExpected types: {arg_type.__annotations__}"
            )
        return typed_dict
    struct_type = struct.get(req_key)
    value = lower_case_dict[req_key.lower()]
    if _require_conversion(value, struct_type):
        typed_dict[req_key] = _do_conversion(value, struct_type)
    else:
        typed_dict[req_key] = value
    return typed_dict


def convert_typed_dict(function_annotations: dict, params: dict) -> dict:
    for arg_name, arg_type in function_annotations.items():
        if arg_name not in params or params[arg_name] is None:
            continue
        arg_value = params[arg_name]
        if getattr(arg_type, "__origin__", None) is Union:
            for union_type in arg_type.__args__:
                if arg_value is None or not _is_typed_dict_type(union_type):
                    continue
                arg_type = union_type  # noqa: PLW2901
                break
        if _is_typed_dict_type(arg_type):
            if not isinstance(arg_value, dict):
                raise TypeError(
                    f"Argument '{arg_name}' expects a dictionary like object but did get '{type(arg_value)} instead.'"
                )
            lower_case_dict = {k.lower(): v for k, v in arg_value.items()}
            struct = arg_type.__annotations__
            typed_dict: dict[str, Any] = {}
            for req_key in arg_type.__required_keys__:
                typed_dict = _handel_conversion(
                    typed_dict, lower_case_dict, struct, req_key, arg_name, arg_type
                )
            for opt_key in arg_type.__optional_keys__:
                typed_dict = _handel_conversion(
                    typed_dict,
                    lower_case_dict,
                    struct,
                    opt_key,
                    arg_name,
                    arg_type,
                    raise_error=False,
                )
            params[arg_name] = typed_dict
    return params


class Deprecated:
    def __str__(self) -> str:
        return ""


deprecated = Deprecated()


class NotSet(Enum):
    """Defines a value that is not set.

    This is used to differentiate between a value that is set to None and
    a value that is not set at all. Example `ForcedColors` has an options
    active, none and null. If user does not not want to give any of
    the `ForcedColors` options, user can use ``not_set`` value. Then keyword
    will not define `ForcedColors` option at all when underlying Playwright
    method(s) is called.
    """

    not_set = "not_set"


class AriaSnapshotMode(Enum):
    """Defines the mode of the AriaSnapshot.

    | =Value=     | =Description= |
    | ``default`` | Standard aria snapshot. |
    | ``ai`` | Snapshot optimized for AI consumption. It includes element references like ``[ref=e2]``, includes snapshots of iframes inside the target and does not wait for a matching element, but fails immediately when no element matches. |
    """

    default = auto()
    ai = auto()


class AriaSnapshotReturnType(Enum):
    """Defines the return type of the AriaSnapshot.

    | =Value=  | =Description= |
    | ``dict`` | returns the snapshot as a dictionary. |
    | ``yaml`` | returns the snapshot as a yaml string. |
    | ``parsed`` | returns the snapshot as a tree of node dictionaries. |

    ``dict`` loads the yaml as it is. Role, name and all annotations of an
    element stay inside the dictionary keys, for example
    ``{'heading "Login Page" [level=1]': None}``.

    ``parsed`` splits that information into separate keys. Every node has
    ``role``, ``name``, ``text``, ``props`` and ``children``, and its values
    are reachable both as ``${node}[role]`` and as ``${node.role}``.
    Annotations without a value, like ``[selected]``, become ``True``,
    ``[level=2]`` becomes an integer and ``box`` uses the same keys as
    `Get BoundingBox`. The ``/url`` entry of a link is an annotation in
    Playwright, not an element, and therefore becomes the ``url`` property of
    the link instead of one of its children.

    == Examples ==

    All outputs below come from the same element of the same page. It offers
    fourteen tag options; the examples stop after the fourth one:

    | `New Browser`    chromium
    | `New Page`       https://robotframework-browser.org/keywords
    | ${snapshot} =    `Get Aria Snapshot`    .rail-top

    === return_type=yaml (default) ===

    | - text: Filter keywords
    | - searchbox "Filter keywords"
    | - group: Version 20.3.0
    | - text: Filter by tag
    | - combobox "Filter by tag":
    |   - option "— Show all tags —" [selected]
    |   - option "Setter (84)"
    |   - option "PageContent (83)"
    |   - option "Getter (45)"

    === return_type=yaml with boxes=True ===

    | - text: Filter keywords
    | - searchbox "Filter keywords" [box=12,77,279,30]
    | - group [box=12,116,279,34]: Version 20.3.0
    | - text: Filter by tag
    | - combobox "Filter by tag" [box=12,158,279,32]:
    |   - option "— Show all tags —" [selected] [box=0,0,0,0]
    |   - option "Setter (84)" [box=0,0,0,0]
    |   - option "PageContent (83)" [box=0,0,0,0]
    |   - option "Getter (45)" [box=0,0,0,0]

    === return_type=yaml with boxes=True and mode=ai ===

    | - generic [ref=f2e1] [box=0,65,303,137]:
    |   - generic [ref=f2e3] [box=12,77,279,30]:
    |     - generic [ref=f2e4] [box=12,77,1,1]: Filter keywords
    |     - searchbox "Filter keywords" [ref=f2e5] [box=12,77,279,30]
    |   - generic [ref=f2e6] [box=12,116,279,74]:
    |     - group [ref=f2e7] [box=12,116,279,34]:
    |       - generic "Version 20.3.0" [ref=f2e8] [cursor=pointer] [box=12,116,157,34]:
    |         - generic [ref=f2e9] [box=22,124,66,18]: Version
    |         - generic [ref=f2e10] [box=96,121,49,22]: 20.3.0
    |     - generic [ref=f2e12] [box=12,158,279,32]:
    |       - generic [ref=f2e13] [box=12,158,1,1]: Filter by tag
    |       - combobox "Filter by tag" [ref=f2e14] [box=12,158,279,32]:
    |         - option "— Show all tags —" [selected] [box=0,0,0,0]
    |         - option "Setter (84)" [box=0,0,0,0]
    |         - option "PageContent (83)" [box=0,0,0,0]
    |         - option "Getter (45)" [box=0,0,0,0]

    === return_type=dict with boxes=True ===

    | [
    |   {
    |     'text': 'Filter keywords'
    |   },
    |   'searchbox "Filter keywords" [box=12,77,279,30]',
    |   {
    |     'group [box=12,116,279,34]': 'Version 20.3.0'
    |   },
    |   {
    |     'text': 'Filter by tag'
    |   },
    |   {
    |     'combobox "Filter by tag" [box=12,158,279,32]': [
    |       'option "— Show all tags —" [selected] [box=0,0,0,0]',
    |       'option "Setter (84)" [box=0,0,0,0]',
    |       'option "PageContent (83)" [box=0,0,0,0]'
    |       'option "Getter (45)" [box=0,0,0,0]'
    |     ]
    |   }
    | ]

    === return_type=parsed with boxes=True ===

    Fully parsed snapshot as Robot Framework dictionary:

    | [
    |   {
    |     'role': 'text',
    |     'name': None,
    |     'text': 'Filter keywords',
    |     'props': {},
    |     'children': []
    |   },
    |   {
    |     'role': 'searchbox',
    |     'name': 'Filter keywords',
    |     'text': None,
    |     'props': {
    |       'box': {
    |         'x': 12,
    |         'y': 77,
    |         'width': 279,
    |         'height': 30
    |       }
    |     },
    |     'children': []
    |   },
    |   {
    |     'role': 'group',
    |     'name': None,
    |     'text': 'Version 20.3.0',
    |     'props': {
    |       'box': {
    |         'x': 12,
    |         'y': 116,
    |         'width': 279,
    |         'height': 34
    |       }
    |     },
    |     'children': []
    |   },
    |   {
    |     'role': 'text',
    |     'name': None,
    |     'text': 'Filter by tag',
    |     'props': {},
    |     'children': []
    |   },
    |   {
    |     'role': 'combobox',
    |     'name': 'Filter by tag',
    |     'text': None,
    |     'props': {
    |       'box': {
    |         'x': 12,
    |         'y': 158,
    |         'width': 279,
    |         'height': 32
    |       }
    |     },
    |     'children': [
    |       {
    |         'role': 'option',
    |         'name': '— Show all tags —',
    |         'text': None,
    |         'props': {
    |           'selected': True,
    |           'box': {
    |             'x': 0,
    |             'y': 0,
    |             'width': 0,
    |             'height': 0
    |           }
    |         },
    |         'children': []
    |       },
    |       {
    |         'role': 'option',
    |         'name': 'Setter (84)',
    |         'text': None,
    |         'props': {
    |           'box': {
    |             'x': 0,
    |             'y': 0,
    |             'width': 0,
    |             'height': 0
    |           }
    |         },
    |         'children': []
    |       },
    |       {
    |         'role': 'option',
    |         'name': 'PageContent (83)',
    |         'text': None,
    |         'props': {
    |           'box': {
    |             'x': 0,
    |             'y': 0,
    |             'width': 0,
    |             'height': 0
    |           }
    |         },
    |         'children': []
    |       },
    |       {
    |         'role': 'option',
    |         'name': 'Getter (45)',
    |         'text': None,
    |         'props': {
    |           'box': {
    |             'x': 0,
    |             'y': 0,
    |             'width': 0,
    |             'height': 0
    |           }
    |         },
    |         'children': []
    |       }
    |     ]
    |   }
    | ]
    """

    dict = auto()
    yaml = auto()
    parsed = auto()


class ContextVideo(TypedDict):
    """The video of a context as the Node side reports it.

    ``video_path`` is ``None`` when the context records no video.
    """

    video_path: str | None
    contextUuid: str


class AdoptedContextReport(TypedDict):
    """A context that a JavaScript extension handed over with ``adoptContext``, as
    the Node side reports it so that Browser registers it like its own contexts.

    ``traceFile`` is empty when the context is not traced. ``contextOptions`` are
    the options the extension passed to ``adoptContext``.
    """

    id: str
    traceFile: str
    contextOptions: dict[str, Any]
    video: ContextVideo


class KeywordCallStackEntry(TypedDict):
    """Information about the keyword call stack.

    ``kwname`` and ``args`` keep the call as it was written in the source. The
    arguments the keyword receives are already converted and would render enums
    and numbers instead of the text the user wrote.
    """

    name: str
    file: str
    line: int
    kwname: str
    args: list[str]


class SelectOptions(TypedDict):
    """Dictionary with the following keys and their values
    "index", "value", "label" and "selected".

    | =Keys= | =Description= |
    | ``index`` | 0 based index of the option. |
    | ``value`` | Value attribute of the option. |
    | ``label`` | Label/Text of the option. |
    | ``selected`` | Boolean if the option is selected. |
    """

    index: int
    value: str
    label: str
    selected: bool


class SelectionStrategy(Enum):
    """SelectionStrategy to be used. Refers to Playwrights ``page.getBy***`` functions. See [https://playwright.dev/docs/locators|Playwright Locators]

    == AltText ==
    All images should have an alt attribute that describes the image. You can locate an image based on the text alternative using page.getByAltText().

    For example, consider the following DOM structure.
    | <img alt="playwright logo" src="/img/playwright-logo.svg" width="100" />

    == Label ==
    Allows locating input elements by the text of the associated ``<label>`` or ``aria-labelledby`` element, or by the ``aria-label`` attribute.

    For example, this method will find inputs by label "Username" and "Password" in the following DOM:

    | <input aria-label="Username">
    | <label for="password-input">Password:</label>
    | <input id="password-input">

    == Placeholder ==
    Allows locating input elements by the placeholder text.

    Example:
    | <input type="email" placeholder="name@example.com" />

    == TestId ==
    Locate element by the test id.

    Currently only the exact attribute ``data-testid`` is supported.

    Example:
    | <button data-testid="directions">Itinéraire</button>

    == Text ==
    Allows locating elements that contain given text.

    Matching by text always normalizes whitespace, even with exact match.
    For example, it turns multiple spaces into one, turns line breaks into spaces and ignores leading and trailing whitespace.
    Input elements of the type button and submit are matched by their value instead of the text content.
    For example, locating by text "Log in" matches <input type=button value="Log in">.

    == Title ==
    Allows locating elements by their title attribute.

    Example:
    | <img alt="playwright logo" src="/img/playwright-logo.svg" title="Playwright" width="100" />
    """

    AltText = "AltText"
    Label = "Label"
    Placeholder = "Placeholder"
    TestID = "TestId"
    Text = "Text"
    Title = "Title"


class RegExp(str):
    @classmethod
    def from_string(cls, string: str) -> "RegExp":
        """Create a (JavaScript) RegExp object from a string.

        The matcher must start with a slash and end with a slash and can be followed by flags.

        Example: ``/hello world/gi``
        Which is equivalent to ``new RegExp("hello world", "gi")`` in JavaScript.

        Following flags are supported:
        | =Flag= | =Description= |
        | g | Global search. |
        | i | Case-insensitive search. |
        | m | Allows ``^`` and ``$`` to match newline characters. |
        | s | Allows ``.`` to match newline characters. |
        | u | "unicode"; treat a pattern as a sequence of unicode code points. |
        | y | Perform a "sticky" search that matches starting at the current position in the target string. |

        See [https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/RegExp|RegExp Object]
        and [https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Regular_expressions|RegExp Guide] for more information.
        """
        match = re.fullmatch(
            r"/(?P<matcher>.*)/(?P<flags>[gimsuy]+)?", string, re.DOTALL
        )
        if not match:
            raise ValueError("Invalid JavaScript RegExp string")
        return cls(string)


class ElementRole(Enum):
    """Role selector does not replace accessibility audits and conformance tests,
    but rather gives early feedback about the ARIA guidelines.

    Many html elements have an implicitly
    [https://w3c.github.io/html-aam/#html-element-role-mappings|defined role]
    that is recognized by the role selector.
    You can find all the [https://www.w3.org/TR/wai-aria-1.2/#role_definitions|supported roles] here.
    ARIA guidelines do not recommend duplicating implicit roles and attributes
    by setting role and/or aria-* attributes to default values."""

    ALERT = auto()
    ALERTDIALOG = auto()
    APPLICATION = auto()
    ARTICLE = auto()
    BANNER = auto()
    BLOCKQUOTE = auto()
    BUTTON = auto()
    CAPTION = auto()
    CELL = auto()
    CHECKBOX = auto()
    CODE = auto()
    COLUMNHEADER = auto()
    COMBOBOX = auto()
    COMPLEMENTARY = auto()
    CONTENTINFO = auto()
    DEFINITION = auto()
    DELETION = auto()
    DIALOG = auto()
    DIRECTORY = auto()
    DOCUMENT = auto()
    EMPHASIS = auto()
    FEED = auto()
    FIGURE = auto()
    FORM = auto()
    GENERIC = auto()
    GRID = auto()
    GRIDCELL = auto()
    GROUP = auto()
    HEADING = auto()
    IMG = auto()
    INSERTION = auto()
    LINK = auto()
    LIST = auto()
    LISTBOX = auto()
    LISTITEM = auto()
    LOG = auto()
    MAIN = auto()
    MARQUEE = auto()
    MATH = auto()
    METER = auto()
    MENU = auto()
    MENUBAR = auto()
    MENUITEM = auto()
    MENUITEMCHECKBOX = auto()
    MENUITEMRADIO = auto()
    NAVIGATION = auto()
    NONE = auto()
    NOTE = auto()
    OPTION = auto()
    PARAGRAPH = auto()
    PRESENTATION = auto()
    PROGRESSBAR = auto()
    RADIO = auto()
    RADIOGROUP = auto()
    REGION = auto()
    ROW = auto()
    ROWGROUP = auto()
    ROWHEADER = auto()
    SCROLLBAR = auto()
    SEARCH = auto()
    SEARCHBOX = auto()
    SEPARATOR = auto()
    SLIDER = auto()
    SPINBUTTON = auto()
    STATUS = auto()
    STRONG = auto()
    SUBSCRIPT = auto()
    SUPERSCRIPT = auto()
    SWITCH = auto()
    TAB = auto()
    TABLE = auto()
    TABLIST = auto()
    TABPANEL = auto()
    TERM = auto()
    TEXTBOX = auto()
    TIME = auto()
    TIMER = auto()
    TOOLBAR = auto()
    TOOLTIP = auto()
    TREE = auto()
    TREEGRID = auto()
    TREEITEM = auto()


class DelayedKeyword:
    def __init__(
        self,
        name: str | None,
        original_name: str | None,
        args: tuple,
        kwargs: dict,
    ):
        self.name = name
        self.original_name = original_name
        self.args = args
        self.kwargs = kwargs

    def __str__(self):
        args = [str(arg) for arg in self.args]
        kwargs = [f"{key}={value}" for key, value in self.kwargs.items()]
        return f"{self.original_name}  {'  '.join(args)}  {'  '.join(kwargs)}".strip()


class BoundingBox(TypedDict, total=False):
    """Bounding box of an element.

    | =Key= | =Description= |
    | ``x`` | The amount of pixel between the left border of the page and the left border of the element. |
    | ``y`` | The amount of pixel between the top border of the page and the top border of the element. |
    | ``width`` | The width of the element, excluding margins. |
    | ``height`` | The height of the element, excluding margins. |
    """

    x: float
    y: float
    width: float
    height: float


class Coordinates(TypedDict, total=False):
    """Coordinates of an element.

    | =Key= | =Description= |
    | ``x`` | The amount of pixel between the left border of the page and the left border of the element. |
    | ``y`` | The amount of pixel between the top border of the page and the top border of the element. |
    """

    x: float
    y: float


class MouseOptionsDict(TypedDict, total=False):
    x: float
    y: float
    options: dict


class ViewportDimensions(TypedDict):
    """Viewport dimensions.

    Viewport is the browsers inner window size that is used to display the page.

    | =Key= | =Description= |
    | ``width`` | page width in pixels. |
    | ``height`` | page height in pixels. |
    """

    width: int
    height: int


class Dimensions(ViewportDimensions):
    """Dimensions of an object in pixels."""


class ShowActionsPosition(StrEnum):
    top_left = "top-left"
    top = "top"
    top_right = "top-right"
    bottom_left = "bottom-left"
    bottom = "bottom"
    bottom_right = "bottom-right"


class ShowActionsCursor(StrEnum):
    pointer = "pointer"
    none = "none"


class ShowActionsStyle(TypedDict, total=False):
    point: str
    highlight: str
    title: str


class ShowActions(TypedDict, total=False):
    duration: int
    position: ShowActionsPosition
    cursor: ShowActionsCursor
    style: ShowActionsStyle


class RecordVideo(TypedDict, total=False):
    """Enables Video recording

    | =Key= | =Description= |
    | ``dir`` | Folder of the videos. |
    | ``size`` | `ViewportDimensions` of the videos. |
    | ``fps`` | Frame rate of the videos. Defaults to 25. Firefox and WebKit record at most 25 frames per second. |
    | ``showActions`` | Annotates the interacted elements in the videos, with the keys below. |

    Keys of ``showActions``:
    | =Key= | =Description= |
    | ``duration`` | How long each annotation is shown, in milliseconds. Defaults to 500. |
    | ``position`` | Position of the action title: ``top-left``, ``top``, ``top-right`` (default), ``bottom-left``, ``bottom`` or ``bottom-right``. |
    | ``cursor`` | ``pointer`` (default) shows a mouse pointer that moves from one action point to the next, ``none`` shows no cursor. |
    | ``style`` | CSS declarations of the annotations: ``point`` for the marker on the action point and ``highlight`` for the box over the element, both shown only when given, and ``title`` for the action title. |

    Examples:
    |  New Context  recordVideo={'dir':'videos', 'size':{'width':400, 'height':200}}
    |  New Context  recordVideo={'dir': 'd:/automation/video'}
    |  New Context  recordVideo={'showActions': {'position': 'bottom', 'style': {'title': 'font-size: 32px'}}}
    """

    dir: str
    size: ViewportDimensions
    fps: int
    showActions: ShowActions


class RecordHarContent(StrEnum):
    embed = "embed"
    attach = "attach"
    omit = "omit"


class RecordHarMode(StrEnum):
    full = "full"
    minimal = "minimal"


class RecordHar(TypedDict, total=False):
    """Enables HAR recording for all pages into to a file.

    If not specified, the HAR is not recorded. Make sure to await context to close for the
    [http://www.softwareishard.com/blog/har-12-spec/|HAR] to be saved.

    | =Key= | =Description= |
    | ``path`` | Path on the filesystem to write the HAR file to. A relative path is relative to the output directory. |
    | ``content`` | How response bodies are stored: ``embed`` stores them in the HAR, ``attach`` writes them as separate files next to the HAR, or into the archive when ``path`` ends with ``.zip``, and ``omit`` leaves them out. Defaults to ``attach`` when ``path`` ends with ``.zip``, otherwise to ``embed``. |
    | ``mode`` | ``full`` (default) records everything. ``minimal`` records only what is needed to replay the HAR and leaves out sizes, timings, pages, cookies and security information. |
    | ``urlFilter`` | Records only the requests whose URL matches. A glob pattern, for example ``**/api/**``, or a JavaScript RegExp enclosed in ``/`` with optional trailing flags, for example ``/api/v\\d+/i``. Such a value is always a RegExp, and an invalid one fails. |
    | ``omitContent`` | Leaves the response bodies out of the HAR. Default is False. Use ``content=omit`` instead. |

    ``mode=minimal`` with a ``urlFilter`` keeps the HAR small, for example to keep it in the
    repository as a test fixture.

    Example:
    | ${har} =    Create Dictionary     path=/path/to/har.file    omitContent=True
    | New Context    recordHar=${har}
    | New Context    recordHar={'path': 'login-api.har', 'mode': 'minimal', 'urlFilter': '**/api/**'}
    """

    omitContent: bool
    path: str
    content: RecordHarContent
    mode: RecordHarMode
    urlFilter: str


class AdoptedContextOptions(TypedDict):
    """Tracing and recording options of a context that a JavaScript extension
    creates and hands over with ``adoptContext``, as ``adopted_context_options``
    returns them. ``None`` means off.

    The keys are named like the options they are meant for, so that they can be
    passed on to the extension function as keyword arguments.
    """

    tracing: str | None
    recordVideo: RecordVideo | None
    recordHar: RecordHar | None
    tracesDir: str


class _HttpCredentials(TypedDict):
    username: str | Secret
    password: str | Secret


class HttpCredentials(_HttpCredentials, total=False):
    """Sets the credentials for http basic-auth.

    ``origin``:
    Restrain sending http credentials on specific origin (scheme://host:port).
    Credentials for HTTP authentication. If no origin is specified, the username and password are sent to any servers upon unauthorized responses.

    Can be defined as robot dictionary or as string literal. Does not reveal secrets
    in Robot Framework logs. Instead, username and password values are resolved internally.
    Please note that if ``enable_playwright_debug`` is enabled in the library import,
    secret will be always visible as plain text in the playwright debug logs, regardless
    of the Robot Framework log level.

    Example as literal:
    | ${pwd} =    Set Variable    1234
    | ${username} =    Set Variable    admin
    | `New Context`
    | ...    httpCredentials={'username': '$username', 'password': '$pwd'}

    Example as robot variable
    | ***** *Variables* *****
    | ${username}=       admin
    | ${pwd}=            1234
    | &{credentials}=    username=$username    password=$pwd
    |
    | ***** *Keywords* *****
    | Open Context
    |    `New Context`    httpCredentials=${credentials}

    """

    origin: str


class _GeoCoordinated(TypedDict):
    longitude: float
    latitude: float


class GeoLocation(_GeoCoordinated, total=False):
    """Defines the geolocation.

    - ``latitude`` Latitude between -90 and 90.
    - ``longitude`` Longitude between -180 and 180.
    - ``accuracy`` *Optional* Non-negative accuracy value. Defaults to 0.
    Example usage: ``{'latitude': 59.95, 'longitude': 30.31667}``"""

    accuracy: float


class _Server(TypedDict):
    server: str


class PdfFormat(Enum):
    """PDF format argument options are

    Letter: 8.5in x 11in
    Legal: 8.5in x 14in
    Tabloid: 11in x 17in
    Ledger: 17in x 11in
    A0: 33.1in x 46.8in
    A1: 23.4in x 33.1in
    A2: 16.54in x 23.4in
    A3: 11.7in x 16.54in
    A4: 8.27in x 11.7in
    A5: 5.83in x 8.27in
    A6: 4.13in x 5.83in
    """

    Letter = "Letter"
    Legal = "Legal"
    Tabloid = "Tabloid"
    Ledger = "Ledger"
    A0 = "A0"
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    A4 = "A4"
    A5 = "A5"
    A6 = "A6"


class PdfMarging(TypedDict):
    """Margins of the pdf.

    Top margin, accepts values labeled with units. Defaults to 0px.
    Right margin, accepts values labeled with units. Defaults to 0px.
    Bottom margin, accepts values labeled with units. Defaults to 0px.
    Left margin, accepts values labeled with units. Defaults to 0px.
    """

    top: str
    right: str
    bottom: str
    left: str


class Media(Enum):
    """Changes the CSS media type of the page.

    The only allowed values are 'screen', 'print' and ``null``.
    Passing null disables CSS media emulation.
    Using False will not define media argument.
    """

    screen = "screen"
    print = "print"
    null = "null"


class ReducedMotion(Enum):
    """Emulates 'prefers-reduced-motion' media feature.

    Supported values are 'reduce', 'no-preference' and ``null``.
    Passing ``null`` disables reduced motion emulation.
    """

    reduce = "reduce"
    no_preference = "no-preference"
    null = "null"


class Proxy(_Server, total=False):
    """Network proxy settings.

    ``server`` Proxy to be used for all requests. HTTP and SOCKS proxies are supported,
     for example http://myproxy.com:3128 or socks5://myproxy.com:3128.
     Short form myproxy.com:3128 is considered an HTTP proxy.

    ``bypass`` *Optional* coma-separated domains to bypass proxy,
    for example ".com, chromium.org, .domain.com".

    ``username`` *Optional* username to use if HTTP proxy requires authentication.

    ``password`` *Optional* password to use if HTTP proxy requires authentication.
    """

    bypass: str
    username: str | Secret
    password: str | Secret


class DownloadInfo(TypedDict):
    """Downloaded file information.

    | =Key= | =Description= |
    | ``saveAs`` | is the path where downloaded file is saved. empty string if the file is not yet fully downloaded. |
    | ``suggestedFilename`` | is the suggested filename that was computed from the ``Content-Disposition`` response header. |
    | ``state`` | is the state of the download. i.e. ``in_progress``, ``finished`` or ``canceled``. |
    | ``downloadID`` | is the unique id of the download. |
    """

    saveAs: str
    suggestedFilename: str
    state: str
    downloadID: str | None


class HeaderEntry(TypedDict):
    """One HTTP header of a `CapturedRequest` or `CapturedResponse`, as listed in ``headersArray``.

    ``name`` keeps the case it was sent with, e.g. ``Set-Cookie``.
    """

    name: str
    value: str


class ServerAddress(TypedDict):
    """IP address and port of the server that sent a `CapturedResponse`."""

    ipAddress: str
    port: int


class SecurityDetails(TypedDict, total=False):
    """TLS details of a `CapturedResponse` received over HTTPS. Each key is optional.

    | =Key= | =Description= |
    | ``issuer`` | Common Name of the certificate issuer. |
    | ``protocol`` | The TLS protocol, e.g. ``TLS 1.3``. |
    | ``subjectName`` | Common Name of the certificate subject. |
    | ``validFrom`` | Unix timestamp in seconds from when the certificate is valid. |
    | ``validTo`` | Unix timestamp in seconds until when the certificate is valid. |
    """

    issuer: str
    protocol: str
    subjectName: str
    validFrom: float
    validTo: float


class RequestFrame(TypedDict):
    """The frame that issued a `CapturedRequest`."""

    url: str
    name: str


class CapturedRequest(TypedDict):
    """A request captured by `Wait For Request`, and the ``request`` of a `CapturedResponse`.

    The keys mirror Playwright's
    [https://playwright.dev/docs/api/class-request|Request]. The value is a Robot Framework
    dictionary, so keys can be accessed as ``${request.method}`` or ``${request}[method]``.

    | =Key= | =Description= |
    | ``url`` | The URL of the request. |
    | ``method`` | The HTTP method, e.g. ``GET`` or ``POST``. |
    | ``headers`` | Dictionary of request headers with lower-case names. Like Playwright's ``headers()`` it leaves out security-related headers such as ``cookie``. |
    | ``allHeaders`` | Dictionary of all request headers, including ``cookie`` and the headers the browser adds. ``None`` in `Wait For Request` unless ``wait_for_all_fields`` is ``True``, and in `Wait For Response` if the browser could not report them, for example because the page closed. |
    | ``headersArray`` | List of dictionaries with ``name`` and ``value``. Unlike the dictionaries it keeps headers that occur several times, and names keep their original case. ``None`` like ``allHeaders``. |
    | ``postData`` | Legacy. The request body, parsed as described in Parsing rules below. Prefer ``postDataBuffer`` or ``postDataJSON``. |
    | ``postDataBuffer`` | The raw request body as ``bytes``, or ``None`` if the request has no body. |
    | ``postDataJSON`` | The request body parsed like Playwright's ``postDataJSON()``: a dictionary for a ``application/x-www-form-urlencoded`` body, the parsed value for a JSON body, otherwise ``None``. |
    | ``resourceType`` | The resource type as the browser sees it, e.g. ``document``, ``xhr``, ``fetch`` or ``image``. |
    | ``isNavigationRequest`` | ``True`` if the request drives a frame navigation. |
    | ``redirectedFrom`` | The URL of the request that was redirected to this one, or ``None``. |
    | ``redirectedTo`` | The URL this request was redirected to, or ``None``. It is ``None`` in `Wait For Request`, because the redirect is not known when the request is sent. |
    | ``frame`` | Dictionary with the ``url`` and ``name`` of the frame that issued the request, or ``None`` if Playwright cannot tell, e.g. for Service Worker requests. |

    = Example =

    A login request sent with ``fetch``, as `Wait For Request` returns it with ``wait_for_all_fields=True``, with made-up values, as JSON. ``postDataBuffer`` is shown as base64 text, the way ``json.dumps`` writes it.

    | {
    |   "url": "https://example.com/api/login",
    |   "method": "POST",
    |   "headers": {
    |     "accept": "application/json",
    |     "content-type": "application/json",
    |     "referer": "https://example.com/login",
    |     "user-agent": "Mozilla/5.0 Chrome/141.0"
    |   },
    |   "allHeaders": {
    |     "accept": "application/json",
    |     "content-type": "application/json",
    |     "referer": "https://example.com/login",
    |     "user-agent": "Mozilla/5.0 Chrome/141.0",
    |     "cookie": "consent=yes"
    |   },
    |   "headersArray": [
    |     {
    |       "name": "Accept",
    |       "value": "application/json"
    |     },
    |     {
    |       "name": "Content-Type",
    |       "value": "application/json"
    |     },
    |     {
    |       "name": "Cookie",
    |       "value": "consent=yes"
    |     },
    |     {
    |       "name": "Referer",
    |       "value": "https://example.com/login"
    |     },
    |     {
    |       "name": "User-Agent",
    |       "value": "Mozilla/5.0 Chrome/141.0"
    |     }
    |   ],
    |   "postData": {
    |     "user": "demo",
    |     "password": "secret"
    |   },
    |   "postDataBuffer": "eyJ1c2VyIjoiZGVtbyIsInBhc3N3b3JkIjoic2VjcmV0In0=",
    |   "postDataJSON": {
    |     "user": "demo",
    |     "password": "secret"
    |   },
    |   "resourceType": "fetch",
    |   "isNavigationRequest": false,
    |   "redirectedFrom": null,
    |   "redirectedTo": null,
    |   "frame": {
    |     "url": "https://example.com/login",
    |     "name": ""
    |   }
    | }

    = Parsing rules =

    ``postData`` is kept as it always was, and its parsing depends on where it is returned:
    - In `Wait For Request` the body is parsed as JSON regardless of the ``content-type``.
      A body that is not valid JSON is returned as a string, and a request without a body
      returns ``None``. JSON is not limited to objects: ``42`` becomes a number and ``true``
      a boolean.
    - As ``request.postData`` of `Wait For Response` the body is parsed as JSON only when the
      request's ``content-type`` contains ``application/json``. Otherwise it is the raw string.

    ``postDataBuffer`` and ``postDataJSON`` are the same in both places.

    = Binary data and JSON =

    ``postDataBuffer`` holds real ``bytes``. The dictionary can still be serialized with
    ``json.dumps``, which writes ``bytes`` as base64 text. Robot Framework's ``&{request} =``
    assignment copies the dictionary the same way, so after it ``postDataBuffer`` is base64
    text. Assign it with ``${request} =`` to keep the real ``bytes``. The variables view of
    the RobotCode debugger reads the dictionary the same way, so it shows ``postDataBuffer``
    as base64 text, while ``${request.postDataBuffer}`` still returns the real ``bytes``.
    """

    url: str
    method: str
    headers: dict[str, str]
    allHeaders: dict[str, str] | None
    headersArray: list[HeaderEntry] | None
    postData: Any
    postDataBuffer: bytes | None
    postDataJSON: Any
    resourceType: str
    isNavigationRequest: bool
    redirectedFrom: str | None
    redirectedTo: str | None
    frame: RequestFrame | None


class MultipartFile(TypedDict, total=False):
    """A checked file of `MultipartFields`: ``path`` as a ``Path``, ``buffer`` as ``bytes``."""

    path: Path
    buffer: bytes
    name: str
    mimeType: str


MULTIPART_FILE_KEYS = ("path", "buffer", "name", "mimeType")


def _kind_of(value: Any) -> str:
    if isinstance(value, Mapping):
        return "a dictionary"
    if isinstance(value, list | tuple):
        return "a list"
    if isinstance(value, bytes | bytearray):
        return "bytes"
    if isinstance(value, str):
        return "a string"
    if value is None:
        return "None"
    return type(value).__name__


# JavaScript's Number::toString writes the digits without an exponent while the decimal
# point is at most 21 digits right and less than 6 zeros left of the first digit.
JS_MAX_POINT = 21
JS_MIN_POINT = -6


def _javascript_float(value: float) -> str:
    """Write ``value`` the way JavaScript's ``String(number)`` does."""
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    mantissa, _, exponent = repr(abs(value)).partition("e")
    whole, _, fraction = mantissa.partition(".")
    digits = (whole + fraction.rstrip("0")).lstrip("0") or "0"
    leading_zeros = len(fraction) - len(fraction.lstrip("0"))
    point = (-leading_zeros if whole == "0" else len(whole)) + int(exponent or 0)
    if len(digits) <= point <= JS_MAX_POINT:
        text = digits + "0" * (point - len(digits))
    elif 0 < point <= JS_MAX_POINT:
        text = f"{digits[:point]}.{digits[point:]}"
    elif JS_MIN_POINT < point <= 0:
        text = "0." + "0" * -point + digits
    else:
        rest = f".{digits[1:]}" if len(digits) > 1 else ""
        text = f"{digits[0]}{rest}e{'+' if point > 0 else '-'}{abs(point - 1)}"
    return sign + text


def javascript_text(value: Any) -> str | None:
    """Write a string, a number or a boolean the way JavaScript's ``String()`` does."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return _javascript_float(value)
    if isinstance(value, str | int):
        return str(value)
    return None


def _check_names(value: Mapping) -> Mapping:
    for name in value:
        if not isinstance(name, str):
            raise ValueError(f"Field names must be strings, got {_kind_of(name)}.")
    return value


def _form_text(name: str, value: Any) -> str:
    text = javascript_text(value)
    if text is None:
        raise ValueError(
            f"Field {name!r} must be a string, a number or a boolean, "
            f"got {_kind_of(value)}."
        )
    return text


def _multipart_file(name: str, file: Mapping) -> MultipartFile:
    unknown = [key for key in file if key not in MULTIPART_FILE_KEYS]
    if unknown:
        raise ValueError(
            f"Multipart file {name!r} has the unknown key {unknown[0]!r}; "
            "the keys are path, buffer, name and mimeType."
        )
    checked = _multipart_file_content(name, file.get("path"), file.get("buffer"))
    for key in ("name", "mimeType"):
        if key in file:
            if not isinstance(file[key], str):
                raise ValueError(
                    f"Multipart file {name!r}: {key!r} must be a string, "
                    f"got {_kind_of(file[key])}."
                )
            checked[key] = file[key]
    if "buffer" in checked and not checked.get("name"):
        raise ValueError(f"Multipart file {name!r} with 'buffer' needs a 'name'.")
    return checked


def _multipart_file_content(name: str, path: Any, buffer: Any) -> MultipartFile:
    if (path is None) == (buffer is None):
        raise ValueError(
            f"Multipart file {name!r} needs either 'path' or 'buffer', "
            f"not {'both' if path is not None else 'neither'}."
        )
    if path is not None:
        if not isinstance(path, str | PathLike):
            raise ValueError(
                f"Multipart file {name!r}: 'path' must be a path, got {_kind_of(path)}."
            )
        return MultipartFile(path=Path(path))
    if isinstance(buffer, str):
        return MultipartFile(buffer=buffer.encode("utf-8"))
    if isinstance(buffer, bytes | bytearray):
        return MultipartFile(buffer=bytes(buffer))
    raise ValueError(
        f"Multipart file {name!r}: 'buffer' must be bytes or a string, "
        f"got {_kind_of(buffer)}."
    )


def _require_mapping(type_name: str, value: Any) -> Mapping:
    if not isinstance(value, Mapping):
        raise ValueError(f"{type_name} must be a dictionary, got {_kind_of(value)}.")
    return value


class FormFields:
    """Form fields: a dictionary of field names and values, used by `HTTP` and `Send API Request`.

    A value is a string, a number or a boolean. Numbers are sent as their text and a boolean
    as ``true`` or ``false``, the way JavaScript writes them. Any other value, such as a
    nested dictionary or a list, fails before the request is sent.

    Names and values are encoded completely, so they can hold any character: a space, ``&``,
    ``=``, ``+`` or ``%`` arrives at the server as written.

    | VAR    &{fields} =    username=demo    password=a&b=c    remember=${True}
    | ${response} =    `HTTP`    /login    POST    form=${fields}
    | # sent as: username=demo&password=a%26b%3Dc&remember=true
    """

    @staticmethod
    def from_dict(value: Mapping) -> dict[str, str]:
        fields = _check_names(_require_mapping("FormFields", value))
        return {name: _form_text(name, item) for name, item in fields.items()}


class QueryParams:
    """Query parameters added to the URL of `Send API Request`: a dictionary or a string.

    The parameters are appended to the query that the URL already has.

    *A dictionary* of parameter names and values is checked like `FormFields`: a value is
    a string, a number or a boolean. Names and values are encoded completely, so they can
    hold any character, also ``&``, ``=``, ``+`` and ``%``. Prefer a dictionary unless the
    query is already at hand as text.

    | VAR    &{params} =    q=rock & roll    page=${2}    exact=${True}
    | ${response} =    `Send API Request`    /api/search?lang=en    params=${params}
    | # sends /api/search?lang=en&q=rock+%26+roll&page=2&exact=true

    *A string* is appended as written; the string ``None`` adds no parameters. Characters that a URL cannot hold, such as a space,
    an umlaut or ``#``, are encoded on the way. The characters that structure a query keep
    that meaning: ``&`` separates parameters, ``=`` separates a name from its value, ``+``
    stands for a space and ``%`` starts an encoded character. Write them as ``%26``,
    ``%3D``, ``%2B`` and ``%25`` to send them as text.

    | ${response} =    `Send API Request`    /api/search    params=q=rock roll&page=2
    | # the server reads q = "rock roll" and page = "2"
    | ${response} =    `Send API Request`    /api/search    params=q=rock %26 roll
    | # the server reads q = "rock & roll"; with a plain & it would read q = "rock " and " roll" = ""
    """

    @staticmethod
    def from_value(value: Mapping | str) -> dict[str, str] | str | None:
        if value == "None":
            return None
        if isinstance(value, str):
            return value
        if not isinstance(value, Mapping):
            raise ValueError(
                f"QueryParams must be a dictionary or a string, got {_kind_of(value)}."
            )
        return FormFields.from_dict(value)


class MultipartFields:
    """Fields of a ``multipart/form-data`` body, used by `HTTP` and `Send API Request`.

    A dictionary of field names and values. A value is a text field or a file:
    - A string, a number or a boolean is a text field, sent like in `FormFields`.
    - A dictionary is a file, with either ``path`` or ``buffer``:

    | =Key= | =Description= |
    | ``path`` | Path of the file to send. A relative path is relative to the working directory of the Robot Framework process. The file name and mime type default to the file's name and the type its extension suggests. |
    | ``buffer`` | The file content as ``bytes``. A string is sent encoded as UTF-8. |
    | ``name`` | The file name the server receives. Required with ``buffer``. |
    | ``mimeType`` | The mime type of the file, e.g. ``image/png``. Defaults to ``application/octet-stream`` with ``buffer``. |

    These four keys are the only ones, spelled as here. Any other value, a dictionary with
    another key such as ``mimetype``, or a file with both or none of ``path`` and
    ``buffer``, fails before the request is sent. So does a string that only looks like a
    dictionary given for the whole argument; create the dictionaries with
    ``VAR`` or ``${{ {...} }}``.

    A file from disk, a file made from text and a text field:
    | VAR    &{avatar} =    path=${CURDIR}/avatar.png
    | VAR    &{notes} =    name=notes.txt    mimeType=text/plain    buffer=Hello
    | VAR    &{fields} =    description=Profile picture    avatar=${avatar}    notes=${notes}
    | ${response} =    `Send API Request`    /api/profile    POST    multipart=${fields}

    The same with inline Python dictionaries:
    | ${response} =    `HTTP`    /api/profile    POST
    | ...    multipart=${{ {'description': 'Profile picture', 'avatar': {'path': 'avatar.png'}} }}
    """

    @staticmethod
    def from_dict(value: Mapping) -> dict[str, str | MultipartFile]:
        fields = _check_names(_require_mapping("MultipartFields", value))
        return {name: _multipart_value(name, item) for name, item in fields.items()}


class JsonSerializable:
    """A value that the keyword sends as JSON: a dictionary, a list, a string, a number, a boolean or ``None``.

    The value is sent as compact JSON, the way JavaScript's ``JSON.stringify`` writes it:
    ``{"id":7,"tags":["new"]}``. A dictionary or a list holds only such values. ``NaN``,
    ``Infinity`` and values JSON cannot hold, such as a set or a date, fail before the
    request is sent.

    Where an argument also takes text, such as ``body`` of `HTTP` or ``data`` of
    `Send API Request`, a string is sent as the text it is, and only the other values are
    sent as JSON. Where the argument is JSON only, such as ``json`` of `Mock Responses`, a
    string is sent as a JSON string, in quotes.

    | VAR    &{order} =    id=${7}    tags=${{ ["new"] }}
    | `HTTP`    /api/orders    POST    ${order}    # sends {"id":7,"tags":["new"]}
    | `Mock Responses`    **/api/orders    json=${{ [] }}    # answers []
    """

    # Every value reaches the keyword, which encodes it and names what JSON cannot hold.
    @staticmethod
    def from_value(value: object) -> Any:
        return value


def _header_value(name: str, value: Any, *, removable: bool) -> str | Secret | None:
    if isinstance(value, Secret) or (value is None and removable):
        return value
    text = javascript_text(value)
    if text is None:
        kinds = (
            "a string, a Secret, a number, a boolean or None"
            if removable
            else ("a string, a Secret, a number or a boolean")
        )
        raise ValueError(f"Header '{name}' must be {kinds}, got {_kind_of(value)}.")
    return text


def _header_names(type_name: str, value: Any) -> Mapping:
    if isinstance(value, str):
        value = TypeInfo.from_type_hint(dict).convert(value, name=type_name)
    headers = _require_mapping(type_name, value)
    for name in headers:
        if not isinstance(name, str):
            raise ValueError(f"Header names must be strings, got {_kind_of(name)}.")
    return headers


class HttpHeaders:
    """HTTP headers: a dictionary of header names and values.

    Used by `HTTP`, `Send API Request`, `Mock Responses` and the ``extraHTTPHeaders`` of
    `New Context` and `New Persistent Context`. Header names are case-insensitive. The
    dictionary can also be written as text, such as ``{"X-Tenant": "a"}``.

    A value is a string, a Robot Framework ``Secret``, a number or a boolean. Numbers are
    sent as their text and a boolean as ``true`` or ``false``, the way JavaScript writes
    them. An empty string sends an empty header. ``None``, a dictionary or a list fails
    before the request is sent. A ``Secret`` is revealed only when it is sent, and header
    values are never logged above ``DEBUG`` level.

    | VAR    ${token: Secret} =    %{API_TOKEN}
    | VAR    &{headers} =    Authorization=${token}    X-Retry=${2}
    | `Send API Request`    /api/orders    headers=${headers}    # X-Retry: 2
    """

    @staticmethod
    def from_dict(value: Mapping | str) -> dict[str, str | Secret]:
        headers = _header_names("HttpHeaders", value)
        return {
            name: _header_value(name, item, removable=False)
            for name, item in headers.items()
        }


class HttpHeaderChanges:
    """Changes to real HTTP headers: a dictionary of header names and new values.

    Used by `Modify Responses`. A value is the same as in `HttpHeaders`: a string, a
    Robot Framework ``Secret``, a number or a boolean. In addition, ``None`` removes the
    header. A given value replaces the real one, whatever its case, and an empty string
    sends the header empty.

    | VAR    &{changes} =    X-Cache=${None}    X-Debug=${True}
    | `Modify Responses`    **/api/orders    headers=${changes}    # removes X-Cache
    """

    @staticmethod
    def from_dict(value: Mapping | str) -> dict[str, str | Secret | None]:
        headers = _header_names("HttpHeaderChanges", value)
        return {
            name: _header_value(name, item, removable=True)
            for name, item in headers.items()
        }


def _multipart_value(name: str, value: Any) -> str | MultipartFile:
    if isinstance(value, Mapping):
        return _multipart_file(name, value)
    text = javascript_text(value)
    if text is None:
        raise ValueError(
            f"Field {name!r} must be a string, a number, a boolean or a file, "
            f"got {_kind_of(value)}."
        )
    return text


class HttpResponse(TypedDict):
    """The response of `HTTP`, read from the response the page's ``fetch`` received.

    The keys mirror the browser's
    [https://developer.mozilla.org/en-US/docs/Web/API/Response|fetch Response]. The value is
    a Robot Framework dictionary, so keys can be accessed as ``${response.status}`` or
    ``${response}[status]``.

    | =Key= | =Description= |
    | ``status`` | The HTTP status code, e.g. ``200``. ``0`` for a response of type ``opaque`` or ``opaqueredirect``. |
    | ``statusText`` | The status text, e.g. ``OK``. Empty over HTTP/2. |
    | ``ok`` | ``True`` if ``status`` is in the range 200-299. |
    | ``url`` | The final URL of the response, after redirects. |
    | ``headers`` | Dictionary of the response headers the page can read, with lower-case names. The browser leaves out ``set-cookie``, joins repeated headers with ``, `` and, for a cross-origin response, shows only the headers CORS exposes. |
    | ``redirected`` | ``True`` if the response is the result of a redirect. |
    | ``type`` | ``basic`` for a same-origin response, ``cors`` for a cross-origin one, ``opaque`` for ``mode=no-cors`` and ``opaqueredirect`` for ``redirect=manual``. |
    | ``body`` | Legacy. Parsed as JSON when the ``content-type`` is JSON, otherwise text. Prefer ``json``, ``text`` or ``bytes``. |
    | ``bytes`` | The raw response body as ``bytes``. Use it for binary content such as images. |
    | ``text`` | The response body decoded as UTF-8, like fetch's ``text()``. Invalid bytes become the replacement character U+FFFD. |
    | ``json`` | The response body parsed as JSON regardless of the ``content-type``. ``None`` if the body is not valid JSON. A body of ``null`` is also ``None``; ``text`` tells the two apart. |

    The keys ``status``, ``statusText``, ``ok``, ``url``, ``bytes``, ``text`` and ``json``
    mean the same as in `CapturedResponse`, so a response of `HTTP` can be compared with
    the one `Wait For Response` captures for the same request. Two keys differ: ``headers``
    holds only what the page can read, while `CapturedResponse` sees every header but
    security-related ones such as ``set-cookie``; and the legacy ``body`` of `HTTP` is parsed as JSON only with a JSON
    ``content-type``, while that of `CapturedResponse` is parsed whenever it is valid
    JSON.

    = Example =

    | {
    |   "status": 200,
    |   "statusText": "OK",
    |   "ok": true,
    |   "url": "https://example.com/api/user",
    |   "headers": {
    |     "content-type": "application/json; charset=utf-8",
    |     "content-length": "33"
    |   },
    |   "redirected": false,
    |   "type": "basic",
    |   "body": {
    |     "user": "demo",
    |     "roles": [
    |       "admin"
    |     ]
    |   },
    |   "bytes": "eyJ1c2VyIjoiZGVtbyIsInJvbGVzIjpbImFkbWluIl19",
    |   "text": "{\\"user\\":\\"demo\\",\\"roles\\":[\\"admin\\"]}",
    |   "json": {
    |     "user": "demo",
    |     "roles": [
    |       "admin"
    |     ]
    |   }
    | }

    ``bytes`` is shown as base64 text, the way ``json.dumps`` writes it.
    """

    status: int
    statusText: str
    ok: bool
    url: str
    headers: dict[str, str]
    redirected: bool
    type: str
    body: Any
    bytes: bytes
    text: str
    json: Any


class APIResponse(TypedDict):
    """The response of `Send API Request`.

    The keys mirror Playwright's
    [https://playwright.dev/docs/api/class-apiresponse|APIResponse]. The value is a Robot
    Framework dictionary, so keys can be accessed as ``${response.status}`` or
    ``${response}[status]``.

    | =Key= | =Description= |
    | ``status`` | The HTTP status code, e.g. ``200``. |
    | ``statusText`` | The status text, e.g. ``OK``. |
    | ``ok`` | ``True`` if ``status`` is in the range 200-299. |
    | ``url`` | The final URL of the response, after redirects. |
    | ``headers`` | Dictionary of all response headers, ``set-cookie`` included, with lower-case names. Repeated headers are joined: ``set-cookie`` with a new line, the others with ``, ``. |
    | ``headersArray`` | List of all response headers as ``name`` and ``value`` dictionaries, with the names as the server sent them and one entry for each repeated header. |
    | ``bytes`` | The raw response body as ``bytes``. Use it for binary content such as images. |
    | ``text`` | The response body decoded as UTF-8. Invalid bytes become the replacement character U+FFFD. |
    | ``json`` | The response body parsed as JSON regardless of the ``content-type``. ``None`` if the body is not valid JSON. A body of ``null`` is also ``None``; ``text`` tells the two apart. |

    ``bytes``, ``text`` and ``json`` follow the same rules as in `HttpResponse` and
    `CapturedResponse`. There is no legacy ``body`` key.

    Assigned with ``&{response} =``, ``bytes`` holds base64 text. Assign with
    ``${response} =`` to get the raw ``bytes``.

    = Example =

    | {
    |   "status": 201,
    |   "statusText": "Created",
    |   "ok": true,
    |   "url": "https://example.com/api/users",
    |   "headers": {
    |     "content-type": "application/json; charset=utf-8",
    |     "set-cookie": "session=abc; Path=/"
    |   },
    |   "headersArray": [
    |     {"name": "Content-Type", "value": "application/json; charset=utf-8"},
    |     {"name": "Set-Cookie", "value": "session=abc; Path=/"}
    |   ],
    |   "bytes": "eyJuYW1lIjoicm9ib3QifQ==",
    |   "text": "{\\"name\\":\\"robot\\"}",
    |   "json": {
    |     "name": "robot"
    |   }
    | }

    ``bytes`` is shown as base64 text, the way ``json.dumps`` writes it.
    """

    status: int
    statusText: str
    ok: bool
    url: str
    headers: dict[str, str]
    headersArray: list[dict[str, str]]
    bytes: bytes
    text: str
    json: Any


class CapturedResponse(TypedDict):
    """A response captured by `Wait For Response`.

    The keys mirror Playwright's
    [https://playwright.dev/docs/api/class-response|Response]. The value is a Robot Framework
    dictionary, so keys can be accessed as ``${response.status}`` or ``${response}[status]``.

    | =Key= | =Description= |
    | ``status`` | The HTTP status code, e.g. ``200``. |
    | ``statusText`` | The status text, e.g. ``OK``. Not all browsers report it. |
    | ``ok`` | ``True`` if ``status`` is in the range 200-299. |
    | ``url`` | The URL of the response. |
    | ``headers`` | Dictionary of response headers with lower-case names. Like Playwright's ``headers()`` it leaves out security-related headers such as ``set-cookie``. |
    | ``allHeaders`` | Dictionary of all response headers, including ``set-cookie``. Several ``set-cookie`` headers are joined with a line break. ``None`` if the browser could not report them, for example because the page closed. |
    | ``headersArray`` | List of dictionaries with ``name`` and ``value``. Unlike the dictionaries it keeps headers that occur several times, and names keep their original case. ``None`` like ``allHeaders``. |
    | ``body`` | Legacy. The response body, parsed as described in Parsing rules below. Prefer ``json``, ``text`` or ``bytes``. |
    | ``bytes`` | The raw response body as ``bytes``. Use it for binary content such as images. |
    | ``text`` | The response body decoded as UTF-8, like Playwright's ``text()``. Invalid bytes become the replacement character U+FFFD. |
    | ``json`` | The response body parsed as JSON regardless of the ``content-type``, like Playwright's ``json()``. ``None`` if the body is not valid JSON. A body of ``null`` is also ``None``; ``text`` tells the two apart. |
    | ``httpVersion`` | The HTTP version, e.g. ``HTTP/1.1`` or ``h2``. ``None`` if Playwright cannot read it, or with ``include_body=False``. |
    | ``serverAddr`` | Dictionary with the ``ipAddress`` and ``port`` of the server. ``None`` if Playwright cannot read it, or with ``include_body=False``. |
    | ``securityDetails`` | ( `SecurityDetails` ) TLS details of a HTTPS response: a dictionary with the optional keys ``issuer`` and ``subjectName`` (certificate Common Names), ``protocol`` (e.g. ``TLS 1.3``), and ``validFrom`` and ``validTo`` (Unix timestamps in seconds). Without TLS it is ``None`` or an empty dictionary, depending on the browser. ``None`` with ``include_body=False``. |
    | ``fromServiceWorker`` | ``True`` if a Service Worker answered the request. |
    | ``request`` | The `CapturedRequest` that this response answers. |

    ``body``, ``bytes``, ``text`` and ``json`` are ``None`` when the body cannot be read, for
    example for a redirect response, or when `Wait For Response` was called with
    ``include_body=False``.

    = Example =

    The response to the login request shown in `CapturedRequest`, with made-up values, as JSON. ``bytes`` and ``request.postDataBuffer`` are shown as base64 text, the way ``json.dumps`` writes them.

    | {
    |   "status": 200,
    |   "statusText": "OK",
    |   "ok": true,
    |   "url": "https://example.com/api/login",
    |   "headers": {
    |     "content-type": "application/json; charset=utf-8",
    |     "content-length": "33"
    |   },
    |   "allHeaders": {
    |     "content-type": "application/json; charset=utf-8",
    |     "content-length": "33",
    |     "set-cookie": "session=abc123; Path=/; HttpOnly\\ntheme=dark; Path=/"
    |   },
    |   "headersArray": [
    |     {
    |       "name": "Content-Type",
    |       "value": "application/json; charset=utf-8"
    |     },
    |     {
    |       "name": "Content-Length",
    |       "value": "33"
    |     },
    |     {
    |       "name": "Set-Cookie",
    |       "value": "session=abc123; Path=/; HttpOnly"
    |     },
    |     {
    |       "name": "Set-Cookie",
    |       "value": "theme=dark; Path=/"
    |     }
    |   ],
    |   "body": {
    |     "user": "demo",
    |     "roles": [
    |       "admin"
    |     ]
    |   },
    |   "bytes": "eyJ1c2VyIjoiZGVtbyIsInJvbGVzIjpbImFkbWluIl19",
    |   "text": "{\\"user\\":\\"demo\\",\\"roles\\":[\\"admin\\"]}",
    |   "json": {
    |     "user": "demo",
    |     "roles": [
    |       "admin"
    |     ]
    |   },
    |   "httpVersion": "h2",
    |   "serverAddr": {
    |     "ipAddress": "203.0.113.10",
    |     "port": 443
    |   },
    |   "securityDetails": {
    |     "issuer": "Example CA",
    |     "protocol": "TLS 1.3",
    |     "subjectName": "example.com",
    |     "validFrom": 1767225600,
    |     "validTo": 1798761599
    |   },
    |   "fromServiceWorker": false,
    |   "request": {
    |     "url": "https://example.com/api/login",
    |     "method": "POST",
    |     "headers": {
    |       "accept": "application/json",
    |       "content-type": "application/json",
    |       "referer": "https://example.com/login",
    |       "user-agent": "Mozilla/5.0 Chrome/141.0"
    |     },
    |     "allHeaders": {
    |       "accept": "application/json",
    |       "content-type": "application/json",
    |       "referer": "https://example.com/login",
    |       "user-agent": "Mozilla/5.0 Chrome/141.0",
    |       "cookie": "consent=yes"
    |     },
    |     "headersArray": [
    |       {
    |         "name": "Accept",
    |         "value": "application/json"
    |       },
    |       {
    |         "name": "Content-Type",
    |         "value": "application/json"
    |       },
    |       {
    |         "name": "Cookie",
    |         "value": "consent=yes"
    |       },
    |       {
    |         "name": "Referer",
    |         "value": "https://example.com/login"
    |       },
    |       {
    |         "name": "User-Agent",
    |         "value": "Mozilla/5.0 Chrome/141.0"
    |       }
    |     ],
    |     "postData": {
    |       "user": "demo",
    |       "password": "secret"
    |     },
    |     "postDataBuffer": "eyJ1c2VyIjoiZGVtbyIsInBhc3N3b3JkIjoic2VjcmV0In0=",
    |     "postDataJSON": {
    |       "user": "demo",
    |       "password": "secret"
    |     },
    |     "resourceType": "fetch",
    |     "isNavigationRequest": false,
    |     "redirectedFrom": null,
    |     "redirectedTo": null,
    |     "frame": {
    |       "url": "https://example.com/login",
    |       "name": ""
    |     }
    |   }
    | }

    = Parsing rules =

    ``body`` is kept as it always was: it is parsed as JSON regardless of the ``content-type``,
    and a body that is not valid JSON is returned as the decoded text. So ``{"a": 1}`` becomes a
    dictionary, ``[1, 2]`` a list, ``42`` a number and ``true`` a boolean, even when the server
    sends them as ``text/plain``. An empty body is an empty string. That holds even when the
    browser keeps no body at all, as WebKit does for a ``204``, ``205`` or ``304`` response or one
    with ``content-length: 0``. ``NaN`` and ``Infinity`` are not valid JSON and stay text.

    ``json`` follows the same parsing but is ``None`` where ``body`` falls back to text. It
    is a string only when the body is a valid JSON string such as ``"abc"``.

    = Binary data and JSON =

    ``bytes`` and ``request.postDataBuffer`` hold real ``bytes``. The dictionary can still be
    serialized with ``json.dumps``, which writes ``bytes`` as base64 text. Robot Framework's
    ``&{response} =`` assignment copies only the outer dictionary the same way, so after it
    ``bytes`` is base64 text while ``request.postDataBuffer`` keeps its real ``bytes``. Assign
    it with ``${response} =`` to keep the real ``bytes`` everywhere:

    | ${response} =    `Wait For Response`    **/logo.png
    | Create Binary File    ${OUTPUT_DIR}/logo.png    ${response.bytes}

    The variables view of the RobotCode debugger reads the dictionary the same way, so it
    shows ``bytes`` and ``request.postDataBuffer`` as base64 text. ``${response.bytes}``
    still returns the real ``bytes``.
    """

    status: int
    statusText: str
    ok: bool
    url: str
    headers: dict[str, str]
    allHeaders: dict[str, str] | None
    headersArray: list[HeaderEntry] | None
    body: Any
    bytes: bytes | None
    text: str | None
    json: Any
    httpVersion: str | None
    serverAddr: ServerAddress | None
    securityDetails: SecurityDetails | None
    fromServiceWorker: bool
    request: CapturedRequest


class NewPageDetails(TypedDict):
    """Return value of `New Page` keyword.

    ``page_id`` is the UUID of the opened page.
    ``video_path`` path to the video or empty string if video is not created.
    """

    page_id: str
    video_path: str


class HighLightElement(TypedDict, total=False):
    """Presenter mode configuration options.

    ``duration`` Sets for how long the selector shall be highlighted. Defaults to ``5s`` => 5 seconds.

    ``width`` Sets the width of the higlight border. Defaults to 2px.

    ``style`` Sets the style of the border. Defaults to dotted.

    ``color`` Sets the color of the border, default is blue. Valid colors i.e. are:
    ``red``, ``blue``, ``yellow``, ``pink``, ``black``

    ``delay`` Sets how long to pause after each highlight. Defaults to ``duration``.
    Set to ``0`` to highlight the elements without slowing down the test.
    """

    duration: timedelta
    width: str
    style: str
    color: str
    delay: timedelta


class HighlightMode(Enum):
    """Highlight mode for the element.

    ``border``: Highlights the element with a border outside of the selected element.
    This is the classic way to highlight an element of Browser librarary.

    ``playwright``: Highlights the element with Playwrights built in function.

    ``both``: Highlights the element with both methods.
    """

    border = auto()
    playwright = auto()
    both = auto()


class SelectorGenerator(Enum):
    """How `Record Selector` writes the selector of the picked element.

    ``playwright``: Playwright's own selector, the one its codegen and `Record Keyword`
    use: role, text, label, placeholder or test id where they identify the element,
    written in Browser selector syntax, for example ``role=button[name="Save"s]``.

    ``css``: A CSS selector built from ids, classes, attributes and the element's
    position, for example ``#login > div.form > button:nth-child(2)``. Frames are
    joined with ``>>>`` and open shadow roots with ``>>``.
    """

    playwright = auto()
    css = auto()


class LambdaFunction:
    @classmethod
    def from_string(cls, string: str) -> "LambdaFunction":
        """Python lambda function.

        The string must start with ``lambda`` and the function must accept one argument.

        Example: ``lambda value: value.lower().replace(' ', '')``
        """
        return eval(string)


FormatterKeywords = Enum(
    "FormatterKeywords",
    {
        "Get Attribute": auto(),
        "Get Browser Catalog": auto(),
        "Get Page Source": auto(),
        "Get Property": auto(),
        "Get Select Options": auto(),
        "Get Style": auto(),
        "Get Text": auto(),
        "Get Title": auto(),
        "Get Url": auto(),
        "LocalStorage Get Item": auto(),
        "SessionStorage Get Item": auto(),
    },
)
FormatterKeywords.__doc__ = """Enum that defines the available keywords for formatters.

Keywords that are not listed here, do not support formatters.
"""

FormatingRules = Enum(
    "FormatingRules",
    {
        "normalize spaces": auto(),
        "strip": auto(),
        "apply to expected": auto(),
        "case insensitive": auto(),
    },
)
FormatingRules.__doc__ = """Enum that defines the available formatters.

    | =Formatter= | =Description= |
    | ``normalize spaces`` | Replaces all kind of spaces with a single space. |
    | ``strip`` | Removes spaces from start and end of the string. |
    | ``apply to expected`` | Applies the formatter also to the expected value. |
    | ``case insensitive`` | Converts the string to lower case. |
"""


# Use Dict instead of dict for setting documenation
FormatterTypes = Dict[  # noqa: UP006
    FormatterKeywords, list[FormatingRules | LambdaFunction]
]
FormatterTypes.__doc__ = """Dictionary that defines the formatters for keywords.

Example Robot Variable:
| *** Variables ***
| @{normalizing_formatters}    strip    normalize spaces    lambda value: value.replace(' ', '')
| &{formatters}    Get Text    @{normalizing_formatters}

Example as literal:
| `Set Assertion Formatters`    {"Get Text": ["strip", "normalize spaces","lambda x: x.replace(' ', '')"]}

"""


def ensure_formatter_type(input_dict: dict):
    formatter_type = {}
    for formatter_keyword, rules in input_dict.items():
        formatter_rules: list[FormatingRules | LambdaFunction] = []
        for rule in rules:
            if isinstance(rule, FormatingRules) or callable(rule):
                formatter_rules.append(rule)
                continue
            try:
                formatter_rules.append(FormatingRules[rule])
            except KeyError as original_error:
                if not (isinstance(rule, str) and rule.startswith("lambda")):
                    raise TypeError(
                        f"'{rule}' is not a valid FormattingRule."
                    ) from original_error
                formatter_rules.append(LambdaFunction.from_string(rule))
        formatter_type[
            (
                FormatterKeywords[formatter_keyword]
                if not isinstance(formatter_keyword, FormatterKeywords)
                else formatter_keyword
            )
        ] = formatter_rules
    return formatter_type


class Scale(Enum):
    """Enum that defines the scale of the screenshot.

    When set to "css", screenshot will have a single pixel per each css pixel on the page.
    For high-dpi devices, this will keep screenshots small. Using "device" option will
    produce a single pixel per each device pixel, so screenshots of high-dpi devices will
    be twice as large or even larger.
    """

    css = auto()
    device = auto()


class SelectionType(Enum):
    """Enum that defines if the current id or all ids shall be returned.

    ``ACTIVE`` / ``CURRENT`` defines to return only the id of the currently active
    instance of a Browser/Context/Page.

    ``ALL`` / ``ANY`` defines to return ids of all instances."""

    CURRENT = "CURRENT"
    ACTIVE = CURRENT
    ALL = "ALL"
    ANY = ALL

    @classmethod
    def create(cls, value: Union[str, "SelectionType"]):
        """Returns the enum value from the given string or not."""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            try:
                return cls[value.upper()]
            except KeyError:
                return value
        return None

    def __str__(self):
        return self.value


class DialogAction(Enum):
    """Enum that defines how to handle a dialog."""

    accept = auto()
    dismiss = auto()


class CookieType(Enum):
    """Enum that defines the Cookie type."""

    dictionary = auto()
    dict = dictionary
    string = auto()
    str = string


CookieSameSite = Enum(
    "CookieSameSite", {"Strict": "Strict", "Lax": "Lax", "None": "None"}
)
CookieSameSite.__doc__ = """Enum that defines the Cookie SameSite type.

It controls whether or not a cookie is sent with cross-site requests, providing some protection against cross-site request forgery attacks (CSRF).

The possible attribute values are:
| = Value = | = Description = |
| ``Strict`` | Means that the browser sends the cookie only for same-site requests, that is, requests originating from the same site that set the cookie. If a request originates from a different domain or scheme (even with the same domain), no cookies with the SameSite=Strict attribute are sent. |
| ``Lax`` | Means that the cookie is not sent on cross-site requests, such as on requests to load images or frames, but is sent when a user is navigating to the origin site from an external site (for example, when following a link). This is the default behavior if the SameSite attribute is not specified. |
| ``None`` | means that the browser sends the cookie with both cross-site and same-site requests. The Secure attribute must also be set when setting this value. |

See [https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Set-Cookie|MDN Set-Cookie] for more information.
"""


class RequestMethod(Enum):
    """Enum that defines the request type."""

    HEAD = auto()
    DELETE = auto()
    GET = auto()
    OPTIONS = auto()
    PATCH = auto()
    POST = auto()
    PUT = auto()


FetchCredentials = Enum(
    "FetchCredentials",
    {"omit": "omit", "same-origin": "same-origin", "include": "include"},
)
FetchCredentials.__doc__ = """Whether `HTTP` sends cookies and HTTP authentication, the fetch ``credentials`` option.

| = Value = | = Description = |
| ``omit`` | Never sends them. |
| ``same-origin`` | Sends them only to the page's own origin. The browser's default. |
| ``include`` | Sends them to every origin, also cross-origin. The server must allow credentials with CORS. |

See [https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#credentials|MDN RequestInit credentials].
"""

FetchRedirect = Enum(
    "FetchRedirect", {"follow": "follow", "error": "error", "manual": "manual"}
)
FetchRedirect.__doc__ = """How `HTTP` handles a redirect response, the fetch ``redirect`` option.

| = Value = | = Description = |
| ``follow`` | Follows the redirect. The browser's default. |
| ``error`` | Fails on a redirect. |
| ``manual`` | Returns the redirect itself as a response of type ``opaqueredirect`` with status ``0``; its headers and body cannot be read. |

See [https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#redirect|MDN RequestInit redirect].
"""

FetchMode = Enum(
    "FetchMode", {"cors": "cors", "no-cors": "no-cors", "same-origin": "same-origin"}
)
FetchMode.__doc__ = """Which cross-origin requests `HTTP` allows, the fetch ``mode`` option.

| = Value = | = Description = |
| ``cors`` | Allows cross-origin requests under the CORS rules. The browser's default. |
| ``no-cors`` | Sends a cross-origin request without CORS. The response is of type ``opaque``: status ``0``, no headers and an empty body. Only ``GET``, ``HEAD`` and ``POST`` with simple headers are allowed. |
| ``same-origin`` | Fails on a cross-origin request. |

See [https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#mode|MDN RequestInit mode].
"""

FetchCache = Enum(
    "FetchCache",
    {
        "default": "default",
        "no-store": "no-store",
        "reload": "reload",
        "no-cache": "no-cache",
        "force-cache": "force-cache",
        "only-if-cached": "only-if-cached",
    },
)
FetchCache.__doc__ = """How `HTTP` uses the browser's HTTP cache, the fetch ``cache`` option.

| = Value = | = Description = |
| ``default`` | Uses the cache by the normal HTTP rules. The browser's default. |
| ``no-store`` | Ignores the cache and does not store the response. |
| ``reload`` | Ignores the cache but stores the response. |
| ``no-cache`` | Asks the server to revalidate a cached response. |
| ``force-cache`` | Uses any cached response, even a stale one. |
| ``only-if-cached`` | Uses only a cached response and fails without one. Requires ``mode=same-origin``. |

See [https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#cache|MDN RequestInit cache].
"""

ReferrerPolicy = Enum(
    "ReferrerPolicy",
    {
        "no-referrer": "no-referrer",
        "no-referrer-when-downgrade": "no-referrer-when-downgrade",
        "same-origin": "same-origin",
        "origin": "origin",
        "strict-origin": "strict-origin",
        "origin-when-cross-origin": "origin-when-cross-origin",
        "strict-origin-when-cross-origin": "strict-origin-when-cross-origin",
        "unsafe-url": "unsafe-url",
    },
)
ReferrerPolicy.__doc__ = """How much of the referrer `HTTP` sends in the ``Referer`` header, the fetch ``referrerPolicy`` option.

The browser's default is ``strict-origin-when-cross-origin``. See
[https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Referrer-Policy|MDN Referrer-Policy]
for what each value sends.
"""

FetchPriority = Enum("FetchPriority", {"high": "high", "low": "low", "auto": "auto"})
FetchPriority.__doc__ = """The priority of an `HTTP` request relative to the page's other requests, the fetch ``priority`` option.

| = Value = | = Description = |
| ``high`` | Higher than other requests of the same kind. |
| ``low`` | Lower than other requests of the same kind. |
| ``auto`` | The browser decides. The default. |

Browsers that do not support it ignore it. See
[https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#priority|MDN RequestInit priority].
"""


class MouseButtonAction(Enum):
    """Enum that defines which `Mouse Button` action to perform."""

    click = auto()
    down = auto()
    up = auto()


class MouseButton(Enum):
    """Enum that defines which mouse button to use."""

    left = auto()
    middle = auto()
    right = auto()


class KeyAction(Enum):
    """Enum that defines which `Keyboard Key` action to perform."""

    down = auto()
    up = auto()
    press = auto()


class KeyboardInputAction(Enum):
    """Enum that defines how `Keyboard Input` adds the text into the page.

    ``insertText`` is mostly similar to pasting of text.

    ``type`` is similar to typing by pressing keys on the keyboard."""

    insertText = auto()
    type = auto()


class KeyboardModifier(Enum):
    """Modifier keys to press while doing other actions.

    Modifiers that are pressed during the `Hover` or `Click`."""

    Alt = auto()
    Control = auto()
    ControlOrMeta = auto()
    Meta = auto()
    Shift = auto()


class SelectAttribute(Enum):
    """Enum that defines the attribute of an <option> element in a <select>-list.

    This defines by what attribute an option is selected/chosen.
    | <select class="my_drop_down">
    |   <option value="0: Object">None</option>
    |   <option value="1: Object">Some</option>
    |   <option value="2: Object">Other</option>
    | </select>

    ``value`` of the first option would be ``0: Object``.

    ``label`` / ``text`` both defines the innerText which would be ``None`` for first element.

    ``index`` 0 indexed number of an option. Would be ``0`` for the first element.

    """

    value = auto()
    label = auto()
    text = label
    index = auto()


class SupportedBrowsers(Enum):
    """Defines which browser shall be started.

    |   =Browser=   | =Browser with this engine=                        |
    | ``chromium``  | Google Chrome, Microsoft Edge (since 2020), Opera |
    | ``firefox``   | Mozilla Firefox                                   |
    | ``webkit``    | Apple Safari, Mail, AppStore on MacOS and iOS     |

    Since [https://github.com/microsoft/playwright|Playwright] comes with a pack of builtin
    binaries for all browsers, no additional drivers e.g. geckodriver are needed.

    All these browsers that cover more than 85% of the world wide used browsers,
    can be tested on Windows, Linux and MacOS.
    Theres is not need for dedicated machines anymore.
    """

    chromium = auto()
    firefox = auto()
    webkit = auto()


ColorScheme = Enum("ColorScheme", ["dark", "light", "no-preference", "null"])
ColorScheme.__doc__ = """Emulates 'prefers-color-scheme' media feature.
        Supported values are 'light', 'dark', 'no-preference' and ``null``.
        Passing ``null`` disables color scheme emulation.
        ``no-preference`` is deprecated.

        See [https://playwright.dev/docs/api/class-page?_highlight=emulatemedia#pageemulatemediaparams |emulateMedia(options)]
        for more details.
"""


Permission = Enum(
    "Permission",
    {
        "accelerometer": "accelerometer",
        "accessibility-events": "accessibility-events",
        "accessibility_events": "accessibility-events",
        "ambient-light-sensor": "ambient-light-sensor",
        "ambient_light_sensor": "ambient-light-sensor",
        "background-sync": "background-sync",
        "background_sync": "background-sync",
        "camera": "camera",
        "clipboard-read": "clipboard-read",
        "clipboard_read": "clipboard-read",
        "clipboard-write": "clipboard-write",
        "clipboard_write": "clipboard-write",
        "geolocation": "geolocation",
        "gyroscope": "gyroscope",
        "local-network-access": "local-network-access",
        "local_network_access": "local-network-access",
        "magnetometer": "magnetometer",
        "midi": "midi",
        "midi-sysex": "midi-sysex",
        "midi_sysex": "midi-sysex",
        "microphone": "microphone",
        "notifications": "notifications",
        "payment-handler": "payment-handler",
        "payment_handler": "payment-handler",
    },
)
Permission.__doc__ = """Enum that defines the permission to grant to a context.

See [https://playwright.dev/docs/api/class-browsercontext#browser-context-grant-permissions |grantPermissions(permissions)]
for more details.
"""


ScrollBehavior = Enum("ScrollBehavior", ["auto", "smooth"])
ScrollBehavior.__doc__ = """Enum that controls the behavior of scrolling.

``smooth``
"""


class SizeFields(Enum):
    """Enum that defines how the returned size is filtered.

    ``ALL`` defines that the size is returned as a dictionary. ``{'width': <float>, 'height': <float>}.``

    ``width`` / ``height`` will return a single float value of the chosen dimension."""

    width = auto()
    height = auto()
    ALL = auto()


class AreaFields(Enum):
    """Enumeration that defines which coordinates of an area should be selected.

    ``ALL`` defines that all fields are selected and a dictionary with all information
    is returned.
    """

    top = auto()
    left = auto()
    bottom = auto()
    right = auto()
    ALL = auto()


class ScrollPosition(TypedDict):
    """Scroll position of an element.

    | =Key= | =Description= |
    | ``top`` | The amount of pixel between the top border of the page and the top border of visible area. |
    | ``left`` | The amount of pixel between the left border of the page and the left border of visible area. |
    | ``bottom`` | The amount of pixel between the top border of the page and the bottom border of visible area. |
    | ``right`` | The amount of pixel between the left border of the page and the right border of visible area. |
    """

    top: float
    left: float
    bottom: float
    right: float


class BoundingBoxFields(Enum):
    """Enumeration that defines which location information of an element should be selected.

    ``x`` / ``y`` defines the position of the top left corner of an element.

    ``width`` / ``height`` defines the size of an elements bounding box.

    ``ALL`` defines that all fields are selected and a dictionary with all information
    is returned.
    """

    width = auto()
    height = auto()
    x = auto()
    y = auto()
    ALL = auto()


class AutoClosingLevel(Enum):
    """Controls when contexts and pages are closed during the test execution.

    If automatic closing level is ``TEST``, contexts and pages that are created during a single test are
    automatically closed when the test ends. Contexts and pages that are created during suite setup are
    closed when the suite teardown ends.

    If automatic closing level is ``SUITE``, all contexts and pages that are created during the test suite
    are closed when the suite teardown ends.

    If automatic closing level is ``MANUAL``, nothing is closed automatically while the test execution
    is ongoing. All browsers, context and pages are automatically closed when test execution ends.

    If automatic closing level is ``KEEP``, nothing is closed automatically while the test execution
    is ongoing. Also, nothing is closed when test execution ends, including the node process. Therefore,
    it is users responsibility to close all browsers, context and pages and ensure that all process
    that are left running after the test execution end are closed. This level is only intended for
    test case development and must not be used when running tests in CI or similar environments.

    Automatic closing can be configured or switched off with the auto_closing_level library import
    parameter.

    See: `Importing`"""

    SUITE = auto()
    TEST = auto()
    MANUAL = auto()
    KEEP = auto()


class ElementState(IntFlag):
    """Enum that defines the state an element can have.

    The following ``states`` are possible:
    | =State=        | =Description= |
    | ``attached``   | to be present in DOM. |
    | ``detached``   | to not be present in DOM. |
    | ``visible``    | to have non or empty bounding box and no visibility:hidden. |
    | ``hidden``     | to be detached from DOM, or have an empty bounding box or visibility:hidden. |
    | ``enabled``    | to not be ``disabled``. |
    | ``disabled``   | to be ``disabled``. Can be used on <button>, <fieldset>, <input>, <optgroup>, <option>, <select> and <textarea>. |
    | ``editable``   | to not be ``readOnly``. |
    | ``readonly``   | to be ``readOnly``. Can be used on <input> and <textarea>. |
    | ``selected``   | to be ``selected``. Can be used on <option>. |
    | ``deselected`` | to not be ``selected``. |
    | ``focused``    | to be the ``activeElement``. |
    | ``defocused``  | to not be the ``activeElement``. |
    | ``checked``    | to be ``checked``. Can be used on <input>. |
    | ``unchecked``  | to not be ``checked``. |
    | ``stable``     | to be both ``visible`` and ``stable``. |
    """

    attached = 1
    detached = 2
    visible = 4
    hidden = 8
    enabled = 16
    disabled = 32
    editable = 64
    readonly = 128
    selected = 256
    deselected = 512
    focused = 1024
    defocused = 2048
    checked = 4096
    unchecked = 8192
    stable = 16384


class ScreenshotFileTypes(Enum):
    """Enum that defines available file types for screenshots."""

    png = auto()
    jpeg = auto()


class ScreenshotReturnType(Enum):
    """Enum that defines what `Take Screenshot` keyword returns.

    - ``path`` returns the path to the screenshot file as ``pathlib.Path`` object.
    - ``path_string`` returns the path to the screenshot file as string.
    - ``bytes`` returns the screenshot itself as bytes.
    - ``base64`` returns the screenshot itself as base64 encoded string.
    """

    path = auto()
    path_string = auto()
    bytes = auto()
    base64 = auto()


class PageLoadStates(Enum):
    """Enum that defines available page load states."""

    load = auto()
    domcontentloaded = auto()
    networkidle = auto()
    commit = auto()


class ReduceMotion(Enum):
    """Emulates ``prefers-reduced-motion`` media feature, supported values are ``reduce``, ``no-preference``."""

    reduce = auto()
    no_preference = auto()


class ForcedColors(Enum):
    """Emulates 'forced-colors' media feature.

    Supported values are 'active', 'none' and ``null``.
    Passing ``null`` disables forced colors emulation.
    """

    active = auto()
    none = auto()
    null = auto()


class ConditionInputs(Enum):
    """
    Following values are allowed and represent the assertion keywords to use:
    | =Value= | =Keyword= |
    | ``Attribute`` | `Get Attribute` |
    | ``Attribute Names`` | `Get Attribute Names` |
    | ``BoundingBox`` | `Get BoundingBox` |
    | ``Browser Catalog`` | `Get Browser Catalog` |
    | ``Checkbox State`` | `Get Checkbox State` |
    | ``Classes`` | `Get Classes` |
    | ``Client Size`` | `Get Client Size` |
    | ``Download State`` | `Get Download State` |
    | ``Element Count`` | `Get Element Count` |
    | ``Element States`` | `Get Element States` |
    | ``Page Source`` | `Get Page Source` |
    | ``Property`` | `Get Property` |
    | ``Scroll Position`` | `Get Scroll Position` |
    | ``Scroll Size`` | `Get Scroll Size` |
    | ``Select Options`` | `Get Select Options` |
    | ``Selected Options`` | `Get Selected Options` |
    | ``Style`` | `Get Style` |
    | ``Table Cell Index`` | `Get Table Cell Index` |
    | ``Table Row Index`` | `Get Table Row Index` |
    | ``Text`` | `Get Text` |
    | ``Title`` | `Get Title` |
    | ``Url`` | `Get Url` |
    | ``Viewport Size`` | `Get Viewport Size` |
    """

    attribute = "get_attribute"
    attribute_names = "get_attribute_names"
    bounding_box = "get_bounding_box"
    browser_catalog = "get_browser_catalog"
    checkbox_state = "get_checkbox_state"
    classes = "get_classes"
    client_size = "get_client_size"
    download_state = "get_download_state"
    element_count = "get_element_count"
    element_states = "get_element_states"
    page_source = "get_page_source"
    property = "get_property"
    scroll_position = "get_scroll_position"
    scroll_size = "get_scroll_size"
    select_options = "get_select_options"
    selected_options = "get_selected_options"
    style = "get_style"
    table_cell_index = "get_table_cell_index"
    table_row_index = "get_table_row_index"
    text = "get_text"
    title = "get_title"
    url = "get_url"
    viewport_size = "get_viewport_size"


class Scope(Enum):
    """Some keywords which manipulates library settings have a scope argument.
    With that scope argument one can set the "live time" of that setting.
    Available Scopes are: ``Global``, ``Suite`` and ``Test`` / ``Task``.
    Is a scope finished, this scoped setting, like timeout, will no longer be used and the previous higher scope setting applies again.

    Live Times:

    - A ``Global`` scope will live forever until it is overwritten by another Global scope.
      Or locally temporarily overridden by a more narrow scope.
    - A ``Suite`` scope will locally override the Global scope and
      live until the end of the Suite within it is set, or if it is overwritten
      by a later setting with Global or same scope.
      Children suite does inherit the setting from the parent suite but also may have
      its own local Suite setting that then will be inherited to its children suites.
    - A ``Test`` or ``Task`` scope will be inherited from its parent suite but when set,
      lives until the end of that particular test or task.

    A new set higher order scope will always remove the lower order scope which may be in charge.
    So the setting of a Suite scope from a test, will set that scope to the robot file suite where
    that test is and removes the Test scope that may have been in place."""

    Global = auto()
    Suite = auto()
    Test = auto()
    Task = Test


class ServiceWorkersPermissions(Enum):
    """Whether to allow sites to register Service workers.

    ``allow``: Service Workers can be registered.

    ``block``: Playwright will block all registration of Service Workers.
    """

    allow = auto()
    block = auto()


class PlaywrightLogTypes(Enum):
    """Enable low level debug information from the playwright to playwright-log.txt file.

    It is possible to disable the creation of playwright-log.txt totally. Mainly useful for the library developers
    and for debugging purposes. Will log everything as plain text, also including secrets. If playwright-log.txt file
    can not be deleted, time.time_ns() is added at the end of file name. Example playwright-log-12345.txt

    ``disabled``: playwright-log.txt is not created at all. All node side logging is lost.
    ``library``: Default, only logging from Browser library node side is written to the playwright-log.txt file.
    ``playwright``: Also includes Playwright log messages to the playwright-log.txt file.
    ``false``: Same as ``library`` and for backwards compatability.
    ``true``: Same as ``playwright`` and for backwards compatibility.
    """

    disabled = auto()
    library = auto()
    playwright = auto()
    false = library
    true = playwright


class PageInfo(TypedDict):
    type: str
    title: str
    url: str
    id: str
    timestamp: float


class ContextInfo(TypedDict):
    type: str
    id: str
    activePage: str
    pages: list[PageInfo]


class BrowserInfo(TypedDict):
    """Dictionary that contains information about a browser instance.

    | =Key= | =Description= |
    | ``type`` | The browser type. e.g. chromium, firefox or webkit. |
    | ``id`` | The unique id of the browser instance. |
    | ``contexts`` | List of context information opened by the browser. |
    | ``activeContext`` | The id of the active context. |
    | ``activeBrowser`` | Boolean if the browser is the currently active browser. |

    Structure:
    | {
    |   'type': ``str``,
    |   'id': ``str``,
    |   'contexts': [
    |       {
    |           'type': ``str``,
    |           'id': ``str``,
    |           'activePage': ``str``,
    |           'pages': [
    |               {
    |                   'type': ``str``,
    |                   'title': ``str``,
    |                   'url': ``str``,
    |                   'id': ``str``,
    |                   'timestamp': ``float``
    |               },
    |               ...
    |           ]
    |       },
    |       ...
    |   ],
    |   'activeContext': ``str``,
    |   'activeBrowser': ``bool``
    | }
    """

    type: str
    id: str
    contexts: list[ContextInfo]
    activeContext: str
    activeBrowser: bool


class FileUploadBuffer(TypedDict):
    """Dictionary that contains information about a file upload buffer.

    | =Key= | =Description= |
    | ``name`` | The name of the file. |
    | ``mimeType`` | The mime type of the file. |
    | ``buffer`` | The file content. |

    Structure:
    | {
    |   'name': ``str``,
    |   'mimeType': ``str``,
    |   'buffer': ``str``
    | }
    """

    name: str
    mimeType: str
    buffer: str


class CoverageType(Enum):
    """Enum that defines the type of coverage to collect.

    ``js``: [https://playwright.dev/docs/api/class-coverage/#coverage-start-js-coverage|JavaScript] coverage.
    ``css``: [https://playwright.dev/docs/api/class-coverage/#coverage-start-css-coverage|CSS] coverage.
    ``all``: Both [https://playwright.dev/docs/api/class-coverage/#coverage-start-css-coverage|CSS] and [https://playwright.dev/docs/api/class-coverage/#coverage-start-js-coverage|JS] coverage.
    """

    js = auto()
    css = auto()
    all = auto()


class ContextOrPage(Enum):
    """Defines whether a keyword works on the active context or the active page.

    - ``Context``: The active context, and so every page in it, also pages opened later.
    - ``Page``: The active page only.

    Each keyword that takes it, for example `Add Init Script` or `Set Extra HTTP Headers`,
    explains what that means for it.
    """

    Context = auto()
    Page = auto()


class AbortErrorCode(Enum):
    """The network error that `Abort Requests` makes an aborted request fail with.

    The members are Playwright's
    [https://playwright.dev/docs/api/class-route#route-abort|error codes]. The page sees
    the request fail with that network error, for example ``net::ERR_TIMED_OUT`` in
    Chromium for ``timedout``. Firefox and WebKit report most codes as one generic failure.

    - ``aborted``: The operation was aborted, by the user or by the page.
    - ``accessdenied``: Permission to access a resource, other than the network, was denied.
    - ``addressunreachable``: The IP address is unreachable.
    - ``blockedbyclient``: The client chose to block the request.
    - ``blockedbyresponse``: The request failed because the response came with requirements
      that were not met, for example ``X-Frame-Options`` or ``Content-Security-Policy``.
    - ``connectionaborted``: The connection timed out because no ACK was received for data sent.
    - ``connectionclosed``: The connection was closed.
    - ``connectionfailed``: The connection attempt failed.
    - ``connectionrefused``: The connection attempt was refused.
    - ``connectionreset``: The connection was reset.
    - ``internetdisconnected``: The Internet connection was lost.
    - ``namenotresolved``: The host name could not be resolved.
    - ``timedout``: The operation timed out.
    - ``failed``: A generic failure. The default.
    """

    aborted = auto()
    accessdenied = auto()
    addressunreachable = auto()
    blockedbyclient = auto()
    blockedbyresponse = auto()
    connectionaborted = auto()
    connectionclosed = auto()
    connectionfailed = auto()
    connectionrefused = auto()
    connectionreset = auto()
    internetdisconnected = auto()
    namenotresolved = auto()
    timedout = auto()
    failed = auto()


class ReloadPages(Enum):
    """Defines which pages `Set Storage State` reloads while it restores the state.

    Restoring a state file that contains IndexedDB does not finish while a page
    of the context holds an open connection to a database of that origin. To get
    around that, the pages are navigated to ``about:blank``, the state is
    restored, and they are navigated back to the url they had before.

    ``affected``: Reloads the pages whose origin has IndexedDB in the state file.
    ``none``: Reloads nothing. The keyword fails immediately when it detects an
    open connection which would block the restore.
    ``all``: Reloads every page of the context.
    """

    affected = auto()
    none = auto()
    all = auto()


class ClockType(Enum):
    """Defines how time is set.

    The recommended approach is to use fixed to set the time to a
    specific value.

    ``fixed``: Sets the fixed time for Date.now() and new Date().
    ``system``: Is only recommended for advanced use cases.
    ``install``: initializes the clock and allows you to:
            ``pause_at``: Pauses the time at a specific time.
            ``fast_forward``: Fast forwards the time.
            ``run_for``: Runs the time for a specific duration.
            ``resume``: Resumes the time.
    """

    fixed = auto()
    system = auto()
    install = auto()


class CLockAdvanceType(Enum):
    """Defines how time is advanced.

    ``fast_forward``: Advance the clock by jumping forward in time.
    ``run_for``: Advance the clock, firing all the time-related callbacks.

    fast_forward will Only fires due timers at most once. This is
    equivalent to user closing the laptop lid for a while and reopening it
    later, after given time.
    """

    fast_forward = auto()
    run_for = auto()


class ClientCertificate(TypedDict, total=False):
    """Defines client certificate.

    - ``origin`` Exact origin that the certificate is valid for. Origin includes https protocol, a hostname and optionally a port.
    - ``certPath`` *Optional* Path to the file with the certificate in PEM format.
    - ``keyPath`` *Optional* Path to the file with the private key in PEM format.
    - ``pfxPath`` *Optional* Path to the PFX or PKCS12 encoded private key and certificate chain.
    - ``passphrase`` *Optional* Passphrase for the private key (PEM or PFX).
    Example usage: ``{'origin': 'https://playwright.dev', 'pfxPath': 'certificate.p12', 'passphrase': 'secret'}``
    """

    origin: str
    certPath: str
    keyPath: str
    pfxPath: str
    passphrase: str


class ClientCredential(TypedDict):
    """Returned client credential.

    - ``id`` Base64url-encoded credential id.
    - ``rpId`` Relying party id (typically the site's effective domain).
    - ``userHandle`` Base64url-encoded user handle.
    - ``privateKey`` Base64url-encoded PKCS#8 (DER) private key.
    - ``publicKey`` Base64url-encoded SPKI (DER) public key.
    Example usage: ``{'id': 'localhost', 'rpId': 'localhost', 'userHandle': 'localhost', 'privateKey': 'localhost', 'publicKey': 'localhost'}``
    """

    id: str
    rpId: str
    userHandle: str
    privateKey: Secret
    publicKey: Secret


class TracingGroupMode(Enum):
    """Defines in what detail level keywords are written to Playwright trace.

    Playwrright trace is a full log of all playwright actions and events that happen in the browser during the test run.
    This includes all API calls, events, logs, network requests, and responses as well as the DOM at every moment during execution.
    This trace can be activated with the ``tracing`` parameter of `New Context` keyword.

    - ``Full`` All keyword calls that run are written to trace as groups even if they do not call Browser keywords. Keywords in IF, TRY or other branches that do not run get no group.
    - ``Browser`` Just Browser library keywords are written to the logs as groups.
    - ``Playwright`` No additional keywords are logged, just the Playwright API calls.

    A keyword goes only to the traces of the contexts it acts on, and a keyword that acts on no
    context, like ``Log``, goes to the trace of the context active when it ends. See
    [https://robotframework-browser.org/docs/concepts/logging#traces|Traces].

    A group is named after the keyword call with the values of its arguments, so
    ``Get Text    id=a    ==    ${tag}`` shows the value of ``${tag}``. A value longer
    than 200 characters is cut, as in the Robot Framework log. Inline Python, like
    ``${{ $x + 1 }}``, and extended variable syntax, like ``${x.upper()}``, stay as
    written, because showing their value would run them a second time. The secret arguments of
    keywords like `Fill Secret` show as ``***``, and the other arguments of those
    keywords stay as written. A
    [https://robotframework.org/robotframework/latest/RobotFrameworkUserGuide.html#secret-variables|Secret]
    variable shows as ``<secret>``.

    """

    Full = auto()
    Browser = auto()
    Playwright = auto()


class TextType(Enum):
    """Defines which Playwright method is used to get the text of an element.

    ``allInnerTexts``: Returns a list of ``node.innerText`` values for all matching nodes.

    ``allTextContents``: Returns a list of ``node.textContent`` values for all matching nodes.

    ``innerText``: Returns the element node.innerText value, which represents the rendered text content of a node and its descendants.

    ``inputValue``: Returns the value for the matching <input> or <textarea> or <select> element.

    ``innerHTML``: Returns the element node.innerHTML value, which is the HTML markup contained within the element, omitting any shadow roots.
    """

    allInnerTexts = auto()
    allTextContents = auto()
    innerText = auto()
    inputValue = auto()
    innerHTML = auto()


InstallableBrowser = Enum(
    "InstallableBrowser",
    {
        "chromium": "chromium",
        "firefox": "firefox",
        "webkit": "webkit",
        "chromium-headless-shell": "chromium-headless-shell",
        "chrome": "chrome",
        "chrome-beta": "chrome-beta",
        "msedge": "msedge",
        "msedge-beta": "msedge-beta",
        "msedge-dev": "msedge-dev",
        "webkit-wsl": "webkit-wsl",
    },
)
InstallableBrowser.__doc__ = """Playwright install targets the library can drive.

`rfbrowser init` and `rfbrowser install` both offer this list. Playwright's
`android`, `chrome-for-testing` and `ffmpeg` targets are left out: the library
cannot drive Android, `chrome-for-testing` installs the same build as
`chromium`, and `ffmpeg` is installed together with the browsers."""


InstallationOptions = Enum(
    "InstallationOptions",
    {
        "with-deps": "--with-deps",
        "dry-run": "--dry-run",
        "list": "--list",
        "force": "--force",
        "only-shell": "--only-shell",
        "no-shell": "--no-shell",
    },
)
InstallationOptionsHelp = {
    "with-deps": "install system dependencies for browsers",
    "dry-run": "do not execute installation, only print information",
    "list": "prints list of browsers from all playwright installations",
    "force": "force reinstall of stable browser channels",
    "only-shell": "only install headless shell when installing chromium",
    "no-shell": "do not install chromium headless shell",
}

ROBOT_FRAMEWORK_BROWSER_NO_SET = "ROBOT_FRAMEWORK_BROWSER_NO_SET"
