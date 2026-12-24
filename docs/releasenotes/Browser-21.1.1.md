# Browser library 21.1.1


[Browser](https://github.com/MarketSquare/robotframework-browser) is a web testing
library for [Robot Framework](http://robotframework.org) that utilizes the
[Playwright](https://github.com/microsoft/playwright) tool internally. Browser
library 21.1.1 is a new release with bug fixes. The CI of
Browser library is sponsored by [Namespace](https://namespace.so). All issues
targeted for Browser library v21.1.1 can be found from the
[issue tracker](https://github.com/MarketSquare/robotframework-browser/issues?q=state%3Aclosed%20milestone%3Av21.1.1).
For first time installation with [pip](https://pip.pypa.io/en/stable/) and
[BrowserBatteries](https://pypi.org/project/robotframework-browser-batteries/)
just run
```bash
   pip install robotframework-browser robotframework-browser-batteries
   rfbrowser install
```
to install the latest available release. If you upgrading
from previous release with [pip](http://pip-installer.org), run
```bash
   pip install --upgrade robotframework-browser robotframework-browser-batteries
   rfbrowser clean-node
   rfbrowser install
```
For first time installation with [pip](http://pip-installer.org) with Browser
library only, just run
```bash
   pip install robotframework-browser
   rfbrowser init
```
If you upgrading from previous release with [pip](http://pip-installer.org), run
```bash
   pip install --upgrade robotframework-browser
   rfbrowser clean-node
   rfbrowser init
```
Alternatively you can download the source distribution from
[PyPI](https://pypi.org/project/robotframework-browser/) and
install it manually. Browser library 21.1.1 was released on Thursday December 24, 2026.
Browser supports Python 3.11+, Node 22/24 LTS and Node 26, and Robot Framework 7.1.1+.
Library was tested with Playwright 1.66.1. BrowserBatteries package was
released with NodeJS 26.15.1.



## Most important enhancements

### bump bundled NodeJS to 26.15.1 ([#5694](https://github.com/MarketSquare/robotframework-browser/issues/5694))

BrowserBatteries now contains NodeJS 26.15.1. The previous release contained NodeJS 26.13.1.

### Type Secret and Fill Secret show the secret in the DEBUG traceback on failure ([#5699](https://github.com/MarketSquare/robotframework-browser/issues/5699))

When `Type Secret` or `Fill Secret` failed, the error message showed the secret as `***`. But the traceback, which Robot Framework writes to the log on the DEBUG level, could show the secret as plain text. This could occur, for example, when the target element was not editable. Now the traceback does not contain the original error, so the secret does not go to the log this way.

## Acknowledgements

### state=Stable does not check for visibility ([#4599](https://github.com/MarketSquare/robotframework-browser/issues/4599))

`Wait For Elements State` with `state=stable` did not check that the element was visible, so the keyword could pass for a hidden element. But the documentation says that `stable` means both visible and stable. Now the keyword first waits until the element is visible, and then until it is stable. Both steps use the same timeout. The keyword fails if the element is hidden, or if it becomes hidden during the wait. Many thanks to @kolkvdta for spotting and reporting the problem. Also many thanks to bunny seo (@bunnyloop7) for providing a fix for the issue.

### Document secure CDP WebSocket URLs in Connect To Browser ([#5689](https://github.com/MarketSquare/robotframework-browser/issues/5689))

The documentation of `Connect To Browser` now tells that `wsEndpoint` also accepts secure `wss://` addresses. A hosted Chrome service can give you a CDP address that starts with `wss://`. Give the complete address, with its path and query, to the keyword and use `use_cdp=True`. The keyword documentation has an example. Keep an address that contains credentials private, and also the logs, because Browser can write the address to the log. Many thanks to @langyi-ship-it for reporting the problem and providing a fix for it.

### Wait For Elements State stable can wait twice the browser timeout when no timeout is given ([#5746](https://github.com/MarketSquare/robotframework-browser/issues/5746))

`Wait For Elements State` with `state=stable` and without the `timeout` argument could wait almost two times the browser timeout before it failed. The keyword waits in two steps, and each step used the full browser timeout. Now the two steps share one browser timeout, the same as when you give the `timeout` argument. Many thanks to Mohanad Yehia (@Mohanad49) for providing a fix for the problem.

## Full list of fixes and enhancements

| ID | Type | Priority | Summary |
|---|---|---|---|
| [#4599](https://github.com/MarketSquare/robotframework-browser/issues/4599) | bug | high | state=Stable does not check for visibility (Acknowledge) |
| [#5694](https://github.com/MarketSquare/robotframework-browser/issues/5694) | bug | high | bump bundled NodeJS to 26.15.1 |
| [#5699](https://github.com/MarketSquare/robotframework-browser/issues/5699) | bug | high | Type Secret and Fill Secret show the secret in the DEBUG traceback on failure |
| [#5153](https://github.com/MarketSquare/robotframework-browser/issues/5153) | bug | medium | Tracing temp directories are never cleaned up when keywords are called from Python outside a Robot Framework run |
| [#5549](https://github.com/MarketSquare/robotframework-browser/issues/5549) | bug | medium | Temporary trace files of a browser opened with `New Browser` stay in the output directory |
| [#5645](https://github.com/MarketSquare/robotframework-browser/issues/5645) | bug | medium | Promise To Wait For Download can return before the download listener is registered |
| [#5651](https://github.com/MarketSquare/robotframework-browser/issues/5651) | bug | medium | Promise To Upload File can return before Node listens for the file chooser |
| [#5689](https://github.com/MarketSquare/robotframework-browser/issues/5689) | bug | medium | Document secure CDP WebSocket URLs in Connect To Browser (Acknowledge) |
| [#5712](https://github.com/MarketSquare/robotframework-browser/issues/5712) | bug | medium | Get Credential fails with a TypeError when no credential matches |
| [#5741](https://github.com/MarketSquare/robotframework-browser/issues/5741) | bug | medium | Waits and new page detection go wrong when the system clock jumps |
| [#5746](https://github.com/MarketSquare/robotframework-browser/issues/5746) | bug | medium | Wait For Elements State stable can wait twice the browser timeout when no timeout is given (Acknowledge) |

Altogether 11 issues. View on the [issue tracker](https://github.com/MarketSquare/robotframework-browser/issues?q=milestone%3Av21.1.1).
