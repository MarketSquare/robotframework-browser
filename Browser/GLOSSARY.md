# Browser Library

The keyword library itself. This context is about **how a keyword call reaches a keyword
body** — there are two routes into the same keyword, and they behave differently on purpose.

## Language

**Robot Framework path**:
A keyword call arriving through `run_keyword`, with arguments already converted by Robot
Framework before the library sees them.
_Avoid_: RF path, dynamic API path

**Python path**:
A keyword call arriving by attribute access on the library instance, from a plain Python
script with no Robot Framework run.
_Avoid_: direct call, native call

**Keyword body**:
The code that runs for a keyword call, whichever path the call took: the Python method of a
library keyword, or the JavaScript function of a **JavaScript extension keyword**.
_Avoid_: bare "body", which in network keywords means an **HTTP body**; implementation

**Keyword table**:
The mapping the **Robot Framework path** reads (`self.keywords`), keyed by Robot name.
_Avoid_: keyword dict, keyword registry

**Attribute table**:
The mapping the **Python path** reads (`self.attributes`), keyed by both the method name and
the Robot name, so one keyword may appear twice.
_Avoid_: attribute dict

**Argument conversion**:
Turning a plain value into the keyword's declared type using Robot Framework's own
converters — `"middle"` into `MouseButton.middle`, `"1.5s"` into a `timedelta`.
_Avoid_: coercion, casting, parsing

**Translation**:
A language package that replaces keywords' Robot names and documentation. A keyword keeps
its method name under a translation; only the name a test calls it by changes.
_Avoid_: localisation, language file

**Run-on-failure keyword**:
The keyword the library runs when a Browser keyword fails on the **Robot Framework path**,
by default `Take Screenshot`. It may be a Browser keyword or any other keyword.
_Avoid_: failure handler, on-failure hook

**Failed page**:
A page that a keyword opened and that the library will remove because that keyword failed.
It still exists while the keyword's failure is being handled, so the failure screenshot shows
it; it is gone by the time the failure reaches the test.
_Avoid_: broken page, dead page

**Load report**:
What a page had and had not loaded at the moment a keyword's wait for it to load timed out:
whether its navigation committed, how far the document got, and which requests were still
outstanding. It answers "did the page never load, or did the wait miss it?"
_Avoid_: load state (that is the `waitUntil` value a keyword waits for), load diagnostics

**JavaScript extension keyword**:
A keyword whose **keyword body** is a function in a `jsextension` module. It is called like any other
keyword, over the **Robot Framework path** or the **Python path**, and a Python library built
on Browser can also call the function by name with `call_js_keyword`.
_Avoid_: JS keyword, extension function (that is the JavaScript side only)

**Adopted context**:
A browser context that a **JavaScript extension keyword** created itself, such as the context of
an Electron app, and handed over with `adoptContext`. From then on Browser owns its lifecycle and
registers it like a context of `New Context`.
_Avoid_: external context, foreign context

**Injected argument**:
An argument of a **JavaScript extension keyword**'s function that the library supplies by
name instead of taking it from the caller: `page`, `context`, `browser`, `logger`,
`playwright`, `adoptContext` and `defaultTimeout`.
_Avoid_: reserved argument, API argument

**Context trace**:
A trace that runs from the moment a context is created, because the test asked for tracing when
it created the context or turned tracing on for the whole run. It is saved when the context
closes, unless it is stopped earlier.
_Avoid_: full trace, context tracing

**Ad-hoc trace**:
A trace that a test starts on purpose on an already open context, to record only part of what
that context does. A test may record several ad-hoc traces one after another on the same
context.
_Avoid_: trace chunk (Playwright's chunks are a different thing), partial trace

**Trace group**:
A keyword's entry in a trace, under which the trace viewer nests what the keyword did on that
trace's context.
_Avoid_: keyword group, trace step

**Target context**:
The context a keyword is about: the one an argument names, or the active one when no argument
does. A keyword can have several, like `Close Context    ALL`.
_Avoid_: touched context, current context

**Init script**:
JavaScript that a context or page runs in every document it loads, before the document's own
scripts. It lives as long as the context or page it was added to; a context's init script also
runs in the context's popups, a page's does not.
_Avoid_: preload script, startup script

**Route rule**:
A rule on a context or page that decides what happens to the matching requests before they
reach the network, for example aborting them. It lives until its context or page closes, it
is removed, or it has used up the number of times it may run. A Page rule stays on the page
it was added to.
_Avoid_: mock, interceptor, route handler; a rule runs for a request, it does not fire or trigger

**Mock response**:
A response that a **route rule** makes up and gives to the page, without sending the request
to the server.
_Avoid_: fake response, fulfilled response, stub

**Script tag**:
JavaScript added to the current document of a page or frame as a `<script>` element. It runs
once, in that document only, and is gone when that page or frame navigates or reloads.
_Avoid_: injected script (an **injected argument** is something else), page script

**Style tag**:
CSS added to the current document of a page or frame, as a `<style>` element or a stylesheet
`<link>`. It lasts until that page or frame navigates or reloads.
_Avoid_: injected style, custom CSS

**Source**:
The JavaScript or CSS that a **script tag**, **style tag** or **init script** is made from,
given inline, as a URL, or as a file. A keyword takes exactly one source; an empty value counts
as not given.
_Avoid_: input, body

**Page request**:
An HTTP request a page makes itself: a navigation, a resource it loads, or a `fetch` in the
page, which is what `HTTP` sends.
_Avoid_: browser request, network request

**API request**:
An HTTP request the library sends through a context, outside any page, as
`Send API Request` does. It shares the context's cookies but is not page traffic.
_Avoid_: API call, backend request, page request

**HTTP body**:
The content of a request or response that a network keyword sends or makes up: the body of a
**page request** or **API request**, of a **mock response**, or one that a **route rule** puts
in place of the real one. The same rules turn a keyword's value into an HTTP body in both
directions; a keyword that follows other rules says so.
_Avoid_: payload, data, postData, bare "body" (that may be a **keyword body**)

**Python side**:
Where Robot Framework and the library run, with the working directory a test's relative paths
start from and `${OUTPUT_DIR}`.
_Avoid_: client side, local side

**Node side**:
Where the Node process and Playwright run. Every file Playwright reads or writes by path is on
the Node side. It may share the filesystem of the **Python side** or have its own.
_Avoid_: server side, remote side, Playwright side

**Test content**:
A file the test sends, receives, uploads or downloads: test data, uploads, downloads saved to a
chosen path, a storage state saved to a chosen path, certificates. A relative path is relative
to the working directory of the **Python side**; a download's is relative to the downloads
folder when the user chose one.
_Avoid_: test file, test data file, input file

**Artifact**:
A file kept for the record after the run: screenshots, PDFs, traces, videos, HAR, coverage. A
relative path is relative to `${OUTPUT_DIR}`. Not Playwright's `Artifact` class, which also
covers downloads.
_Avoid_: output file, log file, report

**Temp file**:
A file the library or Playwright uses only during the run and deletes automatically, such as a
download without a chosen path. When the **Node side** shares the filesystem, the library's
own temp files live under `${OUTPUT_DIR}/browser`; otherwise they live in a temp folder on the
**Node side**. Playwright's own temp files, such as the working files of a trace, live in
Playwright's temp folder on the **Node side** and are deleted when their browser closes.
_Avoid_: scratch file, cache file

**Staging**:
Copying a file to the **Node side**, or back from it, because the **Node side** cannot see the
file at its path. The copy is a **staging file** and is deleted when it is no longer needed.
When the **Node side** shares the filesystem, nothing is staged.
_Avoid_: upload (that is the browser's file upload), transfer, sync

**Environment path**:
A path that only makes sense where the browser runs: the browser executable, the user data
folder, extensions, JavaScript extension modules, coverage configuration. A relative one is
resolved like **test content**, which is only right when the **Node side** shares the
filesystem.
_Avoid_: system path, Node path

**Promise**:
A Browser keyword running in the background, started by `Promise To` or a `Promise To …`
keyword and resolved by `Wait For`.
_Avoid_: future, async keyword, background keyword

**Event wait**:
A keyword that sees only the events that happen after it starts listening, such as a response,
a request, an alert, a file chooser or a download.
_Avoid_: event-based keyword, event keyword

**State wait**:
A keyword that checks what the page is like now, such as an element state or a function's
result, so starting it late loses nothing.
_Avoid_: state-based keyword, polling keyword

## Relationships

- A **promise** of an **event wait** returns only once the **Node side** is listening, so the
  keyword after it cannot fire the event too early. A **promise** of a **state wait** returns
  as soon as it has started.
- A context runs at most one trace at a time, a **context trace** or an **ad-hoc trace**.
  Starting a trace while one is running is a mistake in the test and fails. Stopping works the
  same for both kinds; stopping when nothing is running fails.
- An **ad-hoc trace** has a scope, like the library settings: it is saved when that test or
  suite ends, or when its context closes, whichever comes first. A `Global` one lasts until it
  is stopped or its context closes. On the **Python path** every scope is `Global`.
- A trace that the library ends on its own, when a test or suite ends, is not saved if that test
  or suite passed and the library is set to drop traces of passed tests. A trace the test stops
  or closes itself is always saved. Both kinds of trace follow this rule.
- A **trace group** appears only in the traces of the keyword's **target contexts**, nested
  in the groups of the keywords that called it. A keyword with no **target context**, like
  `Log`, goes to the trace of the context active when it ends. Reading other contexts on the
  way, as `Get Browser Catalog` does, does not make them **target contexts**.
- Both tables hold the *same* keyword methods, stored twice by PythonLibCore. They are
  independent: changing one does not change the other.
- **Argument conversion** happens before the **Robot Framework path** reaches the keyword
  table, and inside the **attribute table** for the **Python path**.
- Trace groups and failure screenshots exist only on the **Robot Framework path**. This is a
  known, accepted difference, not a defect.
- A **failed page** outlives its keyword only on the **Robot Framework path**, where failure
  handling runs; on the **Python path** it is removed as soon as the keyword fails.
- A **load report** belongs to a page, not to a keyword: every keyword that waits for a page to
  load gives one when that wait times out. When `New Page` times out, it is the report of the
  **failed page**.
- **Injected arguments** are filled however a **JavaScript extension keyword** is called.
  Only `defaultTimeout` yields to a caller, and only to a library calling the function by name
  with `call_js_keyword`. Called as a keyword, it always gets the library timeout, which a test
  changes with `Set Browser Timeout`.
- An **init script** has no scope of its own. It ends when its context or page closes, so when
  that happens is decided by the automatic closing level, not by the library's `Scope`. On the
  **Python path** it behaves the same.
- A **route rule** has no scope of its own either, and behaves the same on the **Python
  path**. Unlike an **init script** it can be removed before its context or page closes.
- A **route rule** can abort a request, answer it with a **mock response**, or let it reach the
  server and change the request, the real response, or both. A real response that a rule
  changes is not a **mock response**.
- An **init script** runs in every document its context or page loads, before the document's
  own scripts. A **script tag** runs once, when it is added, in the document it was added
  to.
- An **HTTP body** is either made up, for a **mock response**, a **page request** or an **API
  request**, or it replaces the body of a real request or response that a **route rule**
  changes. A made-up body has no type until the keyword gives it one; a replacement body keeps
  the type of the real message unless its value says otherwise.
- Only a **page request** is seen by `Wait For Request` and `Wait For Response`. An **API
  request** is not, even when a page of the same context is open.
- An **API request** and the **page requests** of its context share one cookie jar: a cookie
  either one receives is there for the other, which then sends it by its own rules.
- Every file a keyword takes is **test content**, an **artifact**, a **temp file** or an
  **environment path**, and that decides what a relative path means. The **Node side** never
  decides it.
- The **Node side** uses a file of **test content** directly only when it is the same file the
  **Python side** sees; otherwise the file goes through **staging**. **Artifacts** that
  Playwright writes during the run stay on the **Node side** when it has its own filesystem.
- An empty path is not a path: it keeps the meaning "not given" in every category.
- An **adopted context** is registered by `call_js_keyword`, from what Node reports when
  `adoptContext` resolves, however the **JavaScript extension keyword** was called.

## Example dialogue

> **Dev:** "I added conversion for Python callers — won't that convert twice under Robot
> Framework?"
> **Domain expert:** "No. Robot Framework reads the keyword table and never touches the
> attribute table, so the Robot Framework path never enters the wrapper at all."
