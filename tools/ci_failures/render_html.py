"""The Report as a page, for someone who will scan it and follow a link.

A Rendering, like `render_json`: it formats what `report.build` produced and
never asks the database anything of its own. What it decides is presentation:
which lines sit behind a disclosure, and which errors are in view. `page.js`
counts the Occurrences in view again for the filters its reader sets, from the
Report's own and over the Report's own denominators.

Everything here is ASCII with the rest as numeric character references: test
names and error messages are arbitrary text, and the page cannot declare its own
encoding.
"""

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .report import (
    FixtureEntry,
    KnownCause,
    LogLine,
    Occurrence,
    Outcome,
    RawMessage,
    Report,
    SignatureVariant,
    TestEntry,
)

Entry = TestEntry | FixtureEntry

_FONTS = "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap"

#: Inlined, so the page is one file that can be saved or sent.
_CSS = Path(__file__).with_name("page.css").read_text(encoding="utf-8")
_JS = Path(__file__).with_name("page.js").read_text(encoding="utf-8")


def _e(value: object) -> str:
    return html.escape(str(value)) if value is not None else ""


def _tile(value: object, label: str, critical: bool = False) -> str:
    return (
        f'<div class="tile{" is-critical" if critical else ""}">'
        f'<span class="value">{_e(value)}</span>'
        f'<span class="label">{_e(label)}</span></div>'
    )


SHOWN_LOG_LINES = 3
# Levels that must never sit behind a disclosure: they are the conclusion.
_LOUD_LEVELS = {"FAIL", "WARN", "ERROR"}


def _log_line(entry: LogLine, skipped: bool = False) -> str:
    level = entry.level or ""
    gap = (
        '<div class="logline gap"><span class="lv"></span><span class="txt">...</span></div>'
        if skipped
        else ""
    )
    return (
        f'{gap}<div class="logline"><span class="lv" data-level="{_e(level)}">{_e(level)}</span>'
        f'<span class="txt">{_e(entry.message)}</span></div>'
    )


def _origin_note(origin: str) -> str:
    return f'<div class="origin">from the {_e(origin)}, not from the test itself</div>'


def _log_html(entries: tuple[LogLine, ...]) -> str:
    """The opening lines and every FAIL or WARN, with the rest behind a disclosure.

    Chronological, which is how they were logged, but the line that names the
    failure is usually near the end rather than the start - the opening lines
    tend to be timeout bookkeeping and dumps - so it is never behind a click.
    """
    if not entries:
        return ""
    origins = {e.origin for e in entries if e.origin}
    note = _origin_note(min(origins)) if len(origins) == 1 else ""
    shown_at = [
        position
        for position, entry in enumerate(entries)
        if position < SHOWN_LOG_LINES or (entry.level or "") in _LOUD_LEVELS
    ]
    rest = [e for position, e in enumerate(entries) if position not in set(shown_at)]
    shown = note + "".join(
        _log_line(
            entries[position],
            # A gap marker means lines were passed over, so it asks about the
            # distance between two positions and never about the lines
            # themselves, which may be identical.
            skipped=index > 0 and position - shown_at[index - 1] > 1,
        )
        for index, position in enumerate(shown_at)
    )
    if not rest:
        return f'<div class="log">{shown}</div>'
    notable = sum(1 for e in rest if (e.level or "") in {"FAIL", "WARN"})
    tail = f", {notable} of them FAIL or WARN" if notable else ""
    return (
        f'<div class="log">{shown}'
        f'<details class="more"><summary>{len(rest)} more line'
        f"{'' if len(rest) == 1 else 's'}{tail}</summary>"
        f"{''.join(_log_line(e) for e in rest)}</details></div>"
    )


def _screenshots_html(screenshots: tuple[str, ...], status: str | None) -> str:
    """Where the pictures are, or why there are none.

    A screenshot is often the quickest way to see what was on screen when a
    keyword failed. When there is none that is a clue in itself: the library
    takes one automatically, so "could not" usually means there was no page.
    """
    if status == "file" and screenshots:
        rows = [
            f'<div><span class="k">{_e("screenshot" if index == 0 else "")}</span>{_e(path)}</div>'
            for index, path in enumerate(screenshots)
        ]
        rows.append(
            '<div><span class="k"></span>'
            '<span class="none">paths are inside the artifact</span></div>'
        )
        return f'<div class="shots">{"".join(rows)}</div>'
    if status == "embedded":
        return (
            '<div class="shots"><div><span class="k">screenshot</span>'
            '<span class="none">embedded in log.html only, not saved as a file</span>'
            "</div></div>"
        )
    if status == "unavailable":
        return (
            '<div class="shots"><div><span class="k">screenshot</span>'
            '<span class="none">none - the library could not take one, so there was '
            "probably no page open</span></div></div>"
        )
    return ""


# How many of the Report's co-failures to name before counting the rest. The
# Report already stopped at CO_FAILURE_LIMIT; this is the page being narrower
# still, and it says how many it did not name.
SHOWN_CO_FAILURES = 3


def _cause_html(cause: KnownCause | None) -> str:
    """What is already known, where a group has been worked out before.

    Placed above the evidence rather than below it, because it changes what the
    reader should do with the rest: an explained group does not want
    re-investigating, it wants its fix verified.
    """
    if not cause or not (cause.cause or cause.fixed_by):
        return ""
    bits = []
    if cause.reference:
        bits.append(f"see {_e(cause.reference)}")
    if cause.recorded:
        bits.append(f"recorded {_e(cause.recorded)}")
    if cause.fixed_by:
        bits.append(
            f"fixed by {_e(cause.fixed_by)}, verified {_e(cause.fix_verified)}"
            if cause.fix_verified
            else f"fixed by {_e(cause.fixed_by)} - not yet verified in CI"
        )
    tail = f'<div class="ref">{" &middot; ".join(bits)}</div>' if bits else ""
    return (
        f'<div class="cause"><div class="hd">known cause</div>'
        f"{_e(cause.cause or 'no cause recorded')}{tail}</div>"
    )


def _occurrence_tags(occurrence: Occurrence) -> list[str]:
    """The small facts about one execution that sit beside its leg."""
    tags = []
    if occurrence.attempt and occurrence.attempt > 1:
        tags.append(f'<span class="otag">attempt {occurrence.attempt}</span>')
    if occurrence.tests_marked:
        tags.append(f'<span class="otag">marked {occurrence.tests_marked}</span>')
    for label, value in (
        ("", occurrence.os_release),
        ("rf ", occurrence.rf),
        ("py ", occurrence.python),
        ("node ", occurrence.node),
    ):
        if value:
            tags.append(f'<span class="otag">{label}{_e(value)}</span>')
    for label, neighbour in (
        ("before", occurrence.previous_run_on_this_leg),
        ("after", occurrence.next_run_on_this_leg),
    ):
        if not neighbour:
            continue
        bad = " is-bad" if neighbour.outcome in Outcome.BAD else ""
        tags.append(f'<span class="otag{bad}">{label} {_e(neighbour.outcome)}</span>')
    if occurrence.retry:
        tags.append(
            '<span class="otag is-rerun">re-run passed</span>'
            if occurrence.retry.passed_on_another_attempt
            else '<span class="otag is-bad">re-run failed again</span>'
        )
    return tags


def _messages_html(messages: tuple[RawMessage, ...]) -> str:
    """The unmasked messages behind the signature.

    The mask is what makes grouping possible and also what throws the evidence
    away: three `Compare Images` failures share a byte-identical box and differ
    by three pixels, and the signature renders all of it as `<n>`.
    """
    if not messages:
        return ""
    body = "".join(
        f'<div class="rawmsg">{_e(message.message)}'
        f'<span class="n">  seen {message.occurrences}x</span></div>'
        for message in messages
    )
    total = len(messages)
    return (
        f'<details class="raw"><summary>{total} distinct message'
        f"{'' if total == 1 else 's'} behind this signature</summary>{body}</details>"
    )


# One spelling is not a variant of anything, and saying "spelled 1 ways" beside
# a signature that is already on the page is noise.
VARIANTS_WORTH_SHOWING = 2


def _variants_html(variants: tuple[SignatureVariant, ...]) -> str:
    """The spellings a case-folded Group merged.

    Two libraries implement the same gRPC deadline and whichever timer fires
    first names the error, so the spelling says which side gave up - real
    information, and still no reason to call one problem two.
    """
    if len(variants) < VARIANTS_WORTH_SHOWING:
        return ""
    body = "".join(
        f'<div class="v">{_e(variant.signature)}'
        f'<span class="n">  {variant.occurrences}x</span></div>'
        for variant in variants
    )
    return (
        f'<details class="variants"><summary>spelled {len(variants)} ways'
        f"</summary>{body}</details>"
    )


def _changes_html(changes: dict | None, bounded: bool) -> str:
    """What is new, gone or moved since somebody last took a baseline.

    Absence is three different facts and the page has to say which: no baseline
    was ever taken, the report is windowed and has none it could compare with,
    or a baseline exists and nothing moved.
    """
    if changes is None:
        why = (
            "A windowed report has no baseline it can compare with: one is never "
            "taken from a window, so the only baseline available covers more "
            "data and would report every group as having shrunk."
            if bounded
            else "No baseline has been taken. <code>inv ci-report --mark-seen</code> "
            "records what this report said, so the next one can say what moved."
        )
        return (
            "  <section>\n    <h2>Since the last report</h2>\n"
            f'    <p class="section-note">{why}</p>\n  </section>\n'
        )
    rows = []
    for kind in ("new", "grew", "shrank", "gone"):
        for change in changes.get(kind, []):
            was, now = change.get("was"), change.get("now")
            if was is not None and now is not None:
                counts = f"{was} &rarr; {now}"
            elif now is not None:
                counts = f"{now} failure(s)"
            else:
                counts = f"was {was}"
            rows.append(
                f'      <div class="chg"><span class="tag" data-kind="{kind}">'
                f'{kind}</span><span class="subj">{_e(change.get("subject"))}</span>'
                f'<span class="was">{counts}</span></div>\n'
            )
    taken = changes.get("compared_with")
    note = (
        f"Against the baseline taken {_e(taken[:16])}."
        if taken
        else "Against the last baseline."
    )
    body = (
        f'    <div class="changed">\n{"".join(rows)}    </div>\n'
        if rows
        else '    <p class="section-note">Nothing has moved.</p>\n'
    )
    return (
        "  <section>\n    <h2>Since the last report</h2>\n"
        f'    <p class="section-note">{note}</p>\n{body}  </section>\n'
    )


def _about_html(about: dict) -> str:
    """The rules the numbers were built on, so they are read rather than inferred.

    The same text the document carries, rendered rather than restated. The page
    used to make three of these claims in its own prose, which is two authors of
    one rule and nothing keeping them in agreement.
    """
    items = "".join(
        f"      <dt>{_e(name)}</dt>\n      <dd>{_e(rule)}</dd>\n"
        for name, rule in about.items()
    )
    return (
        '  <section>\n    <details class="rules">'
        f"<summary>How these numbers are built &mdash; {len(about)} rules</summary>\n"
        f"    <dl>\n{items}    </dl></details>\n  </section>\n"
    )


@dataclass(frozen=True)
class _Status:
    """Where the work on one error stands. `key` is what the page filters on."""

    key: str
    chip: str


def _status(entry: Entry) -> _Status:
    """Resolved is a merged fix, which is what `fixed_by` records.

    Except where a Verified error has an Occurrence after the day it was
    Verified, which filing under resolved would hide. Whether the fix did not
    hold is not said here: that is asked of git, by `verify.py`.
    """
    cause = entry.known_cause
    if not cause or not cause.fixed_by:
        return _Status("open", "known cause" if cause and cause.cause else "")
    if not cause.fix_verified:
        return _Status("fixed", "fix merged")
    if _last_seen(entry) > cause.fix_verified:
        return _Status("open", "failed since")
    return _Status("verified", "fix verified")


def _last_seen(entry: Entry) -> str:
    return max((o.at or "" for o in entry.occurrences), default="")[:10]


def _by_subject(report: Report) -> list[list[Entry]]:
    """Every error of one Subject together, the Subject that failed most first.

    The Report's unit stays the Group. Listing by Subject is this page's
    decision, and each error keeps its own counts, status and Occurrences.
    """
    subjects: dict[tuple[str, str], list[Entry]] = {}
    entries: list[Entry] = [*report.test_failures, *report.fixture_failures]
    for entry in entries:
        subjects.setdefault((entry.scope, _subject(entry)), []).append(entry)
    return sorted(
        subjects.values(), key=lambda errors: -sum(e.counts.failures for e in errors)
    )


def _subject(entry: Entry) -> str:
    return entry.suite if isinstance(entry, FixtureEntry) else entry.test


def _suite_and_name(entry: Entry) -> tuple[str, str]:
    """A Subject's full name in two: what it is in, with its dot, and its own."""
    if isinstance(entry, FixtureEntry):
        # Nothing stores a suite's own name, and "Suite 1.1" holds a dot. One
        # between two digits is taken to be part of the name.
        own = re.split(r"(?<!\d)\.|\.(?!\d)", entry.suite)[-1]
    else:
        own = entry.name
    return _subject(entry).removesuffix(own), own


def _scope_label(entry: Entry) -> str:
    return entry.scope.replace("_", " ") if isinstance(entry, FixtureEntry) else ""


def _item_html(index: int, errors: list[Entry]) -> str:
    """One row of the list. Its numbers depend on the filters, so page.js writes
    them."""
    name = _subject(errors[0])
    scope = _scope_label(errors[0])
    return (
        f'<button class="item" type="button" data-panel="panel-{index}" '
        f'data-search="{_e(name.lower())}"><span class="n"></span>'
        f'<span><span class="name">{_e(_suite_and_name(errors[0])[1])}</span>'
        f'<span class="meta">{f"{_e(scope)} &middot; " if scope else ""}'
        '<span class="errors"></span> &middot; <span class="last"></span>'
        "</span></span></button>\n"
    )


def _platforms_html(entry: Entry) -> str:
    """How often each Platform ran this Subject; page.js adds how often it broke.

    Not from `Rate`, whose failures are of every error the Subject ever had and
    would disagree with the errors shown beside them.
    """
    ran: dict[str, int] = {}
    for rate in entry.rates:
        ran[rate.platform or "?"] = ran.get(rate.platform or "?", 0) + rate.ran
    rows = [
        f'<div class="platform" data-platform="{_e(platform)}" data-ran="{runs}">'
        f'<span>{_e(platform)}</span><span class="track"><span class="fill"></span>'
        '</span><span class="tally"></span></div>'
        for platform, runs in sorted(ran.items())
    ]
    if entry.never_ran_on:
        rows.append(
            f'<div class="never">never ran on {_e(", ".join(entry.never_ran_on))}</div>'
        )
    return f'<div class="platform-bars">{"".join(rows)}</div>'


def _error_row_html(index: int, entry: Entry, status: _Status) -> str:
    where = entry.where_to_look
    at = " &mdash; ".join(
        _e(part) for part in (where.keyword, where.keyword_defined) if part
    )
    kind = where.keyword_owner or where.keyword_kind
    badge = (
        f'<span class="kind" data-kind="{_e(where.keyword_kind)}">{_e(kind)}</span>'
        if at and kind
        else ""
    )
    search = " ".join(
        part for part in (entry.signature, where.keyword, where.keyword_defined) if part
    )
    chip = (
        f'<span class="chip" data-status="{status.key}">{status.chip}</span>'
        if status.chip
        else ""
    )
    return (
        f'<tr class="error-row" tabindex="0" data-error="{index}" '
        f'data-status="{status.key}" '
        f'data-first="{entry.counts.first_attempt.failures}" '
        f'data-search="{_e(search.lower())}">'
        '<td><b class="n"></b></td>'
        f'<td><div class="signature{"" if entry.signature else " is-empty"}">'
        f"{_e(entry.signature) or 'no message recorded'}</div>"
        f'<div class="at-keyword">{at}{badge}</div></td>'
        f'<td>{chip}</td><td class="date"></td></tr>\n'
    )


def _error_detail_html(index: int, entry: Entry) -> str:
    """What is known of one error beyond its row."""
    marked = (
        f'<div class="affected">marked {entry.counts.test_rows_marked_failed} '
        f"test row(s) failed: {_e(', '.join(entry.affected_tests)) or '-'}</div>"
        if isinstance(entry, FixtureEntry)
        else ""
    )
    counted = (
        marked
        + _variants_html(entry.signature_variants)
        + _messages_html(entry.raw_messages)
    )
    # The Report does not hold these per Platform, so they are labelled instead.
    note = '<div class="every-platform" hidden>The counts below are of every platform.</div>'
    body = _cause_html(entry.known_cause) + (note + counted if counted else "")
    return f'<div class="error-detail" data-error="{index}" hidden>{body}</div>\n'


def _failure_row_html(error: int, occurrence: Occurrence) -> str:
    links = "".join(
        f'<td><a href="{_e(url)}">{label}</a></td>' if url else "<td></td>"
        for label, url in (
            ("run", occurrence.run_url),
            ("artifact", occurrence.artifact_url),
        )
    )
    # The commit, because it is the question Occurrences exist to answer: four
    # failures on one commit is that commit, and four across four is a standing
    # problem.
    return (
        f'<tr class="failure-row" tabindex="0" data-error="{error}" '
        f'data-platform="{_e(occurrence.platform or "?")}" '
        f'data-at="{_e(occurrence.at)}">'
        f'<td class="date">{_e((occurrence.at or "")[:10])}</td>'
        f"<td>{_e(occurrence.leg or '?')}</td>"
        f"<td>{_e((occurrence.commit or '')[:7])}</td>{links}</tr>\n"
    )


def _also_failed_html(occurrence: Occurrence) -> str:
    if not occurrence.also_failed_in_this_leg:
        return ""
    names = [
        f"{item.subject} ({item.scope.replace('_', ' ')})"
        if item.scope in ("suite_setup", "suite_teardown")
        else item.subject
        for item in occurrence.also_failed_in_this_leg[:SHOWN_CO_FAILURES]
    ]
    # Counted against everything the Report found, not only what it listed, or a
    # leg with more than CO_FAILURE_LIMIT co-failures would understate how much
    # went down with it.
    rest = (
        len(occurrence.also_failed_in_this_leg)
        + occurrence.also_failed_in_this_leg_not_listed
        - len(names)
    )
    tail = f" and {rest} more" if rest > 0 else ""
    return (
        f'<div class="oalso">also failed here: {_e("; ".join(names))}{_e(tail)}</div>'
    )


def _evidence_html(occurrence: Occurrence) -> str:
    """What surrounded one Occurrence, what it logged and its pictures.

    No verdict is drawn from any of it. `before` and `after` are what the same
    leg did, and a re-run that never happened says nothing at all, because
    nothing here retries automatically.
    """
    body = _log_html(occurrence.log) + _screenshots_html(
        occurrence.screenshots, occurrence.screenshot_status
    )
    if not body:
        body = '<div class="never">nothing logged</div>'
    return (
        f'<div class="evidence" hidden><h3>Log of {_e((occurrence.at or "")[:10])}</h3>'
        f'<div class="around">{"".join(_occurrence_tags(occurrence))}</div>'
        f"{_also_failed_html(occurrence)}"
        f"{body}</div>\n"
    )


def _panel_html(index: int, errors: list[Entry]) -> str:
    """Everything about one Subject: its errors, its failures, one log at a time."""
    first = errors[0]
    suite, own = _suite_and_name(first)
    scope = _scope_label(first)
    if isinstance(first, FixtureEntry):
        ran, unit = first.counts.suite_runs, "suite runs"
    else:
        ran, unit = first.counts.ran, "runs"
    test_file = first.where_to_look.test_file
    failures = sorted(
        (
            (number, occurrence)
            for number, entry in enumerate(errors)
            for occurrence in entry.occurrences
        ),
        key=lambda pair: pair[1].at or "",
        reverse=True,
    )
    return f"""<div class="panel" id="panel-{index}" data-ran="{ran}" data-unit="{unit}"
  data-first-ran="{first.counts.first_attempt.ran}" hidden>
{f'<div><span class="scope">{_e(scope)}</span></div>' if scope else ""}
<div class="title"><span class="suite">{_e(suite)}</span>{_e(own)}</div>
{f'<div class="where"><div><span class="k">test</span>{_e(test_file)}</div></div>' if test_file else ""}
<div class="measures"><div class="magnitude"></div>{_platforms_html(first)}</div>
<div><h3>Errors it failed on <span class="hint">click one to see only its failures</span></h3>
<div class="box"><table>
{"".join(_error_row_html(n, e, _status(e)) for n, e in enumerate(errors))}</table></div></div>
{"".join(_error_detail_html(n, e) for n, e in enumerate(errors))}<div><h3 class="tally-of-failures"></h3>
<div class="box"><table>
{"".join(_failure_row_html(n, o) for n, o in failures)}</table></div></div>
{"".join(_evidence_html(o) for _, o in failures)}</div>
"""


_FILTERS = """<form class="filters">
<select name="status" aria-label="Status"><option value="open">Not resolved</option><option value="fixed">Fix merged, not verified</option><option value="verified">Fix verified</option><option value="">Any status</option></select>
<select name="platform" aria-label="Platform"><option value="">Any platform</option>{platforms}</select>
<select name="days" aria-label="Last seen"><option value="">Any time</option><option value="7">Seen in the last 7 days of data</option><option value="14">Seen in the last 14 days of data</option><option value="30">Seen in the last 30 days of data</option></select>
<label><input type="checkbox" name="repeated"> <span class="once"></span></label>
<input type="search" name="search" placeholder="Search error, test, keyword" aria-label="Search">
<select name="sort" aria-label="Order"><option value="count">Most failures first</option><option value="last">Latest first</option></select>
<span class="summary" role="status"></span>
</form>"""


def _failures_html(report: Report) -> str:
    """The list on the left, the chosen Subject on the right.

    Everything is in the page and page.js decides what is hidden. The counts are
    written there too: they are of the failures the filters leave, and a number
    written here as well would be a second author of it.
    """
    subjects = _by_subject(report)
    platforms = "".join(
        f"<option>{_e(name)}</option>"
        for name in sorted({row.platform for row in report.platforms if row.platform})
    )
    return (
        _FILTERS.replace("{platforms}", platforms)
        + f"""
<noscript><p class="section-note">This list needs JavaScript.</p></noscript>
<div class="failures" data-until="{_e(report.window.until)}">
<div class="list">
{"".join(_item_html(n, errors) for n, errors in enumerate(subjects))}</div>
<div class="detail"><p class="nothing" hidden>Nothing matches these filters.</p>
{"".join(_panel_html(n, errors) for n, errors in enumerate(subjects))}</div>
</div>
<script>{_JS}</script>"""
    )


def page(report: Report) -> str:
    """The whole page, from a Report that is already built."""
    summary = report.window
    groups = report.test_failures
    fixtures = report.fixture_failures
    rate = (summary.failures / summary.results) if summary.results else 0
    ingested_span = (
        f"{(summary.since or '')[:10]} to {(summary.until or '')[:10]}"
        if summary.since
        else "no runs ingested"
    )
    # A saved page has to say which question it answers: an all-history report
    # and a `--days 3` one are the same document with incomparable numbers, and
    # both are written to the same path.
    scope = (
        f"{summary.label}, {summary.runs} run(s)" if summary.bounded else ingested_span
    )
    # A Window wider than the archive answers over the archive. Both halves were
    # already on this page - the label above and the ingested span - and nothing
    # put them next to each other, so the disagreement had to be spotted.
    short_note = (
        f'<div class="window short">Asked from {_e(summary.short.asked_from)}; '
        f"the archive begins {_e(summary.short.holds_from)}, so "
        f"{summary.short.missing_days} day(s) of the question were never "
        "ingested. Every count and rate below covers what is here.</div>"
        if summary.short
        else ""
    )

    if groups or fixtures:
        body = _failures_html(report)
    elif summary.bounded:
        body = (
            f'<div class="empty">No test failures in {_e(summary.label)}. '
            f"{summary.runs} run(s) and {summary.legs} matrix leg(s) "
            "examined.</div>"
        )
    else:
        body = '<div class="empty">No failures in the ingested runs.</div>'

    busiest = max((p.per_leg for p in report.platforms), default=0)
    platform_rows = "".join(
        f"""      <div class="prow">
        <span class="pname">{_e(" · ".join(part for part in (p.install, p.platform) if part))}</span>
        <div class="ptrack"><div class="pfill" style="width: {(p.per_leg / busiest * 100) if busiest else 0:.1f}%"></div></div>
        <span class="pnum">{p.failures} in {p.legs} legs</span>
      </div>
"""
        for p in report.platforms
    )
    platform_section = (
        f"""  <section>
    <h2>Failures per matrix leg, by platform and install</h2>
    <p class="section-note">Per leg, not in total: the matrix does not run the platforms an
    equal number of times, so raw counts would describe the matrix rather than the platforms.
    The installs run differently, so they are counted apart: since 2026-11-14 a source leg
    shares one node process and runs with coverage, the others start one per executor; before,
    a source leg was one parallel shard and the others ran a whole suite serially.</p>
    <div class="platforms">
{platform_rows}    </div>
  </section>
"""
        if report.platforms
        else ""
    )

    # Formatted outside the page template: a nested same-quote f-string needs
    # Python 3.12+, above the supported floor, and `ruff format` will happily
    # rewrite it back into one if the expression sits inline.
    changes_section = _changes_html(report.since_last_report, summary.bounded)
    about_section = _about_html(report.about)
    result_count = f"{summary.results:,}"
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    newest = summary.latest_run
    # A first-attempt rate is a floor while any leg is unplaced, and a page that
    # does not say so is a page that reads as if it were not.
    unknown = summary.legs_with_unknown_attempt
    unknown_note = (
        f'  <p class="section-note">{unknown} leg(s) could not be placed on an '
        "attempt, so the first-attempt rates are a floor.</p>"
        if unknown
        else ""
    )
    newest_failures = (
        f" &middot; {newest.failures} failure(s) in the newest run" if newest else ""
    )
    return f"""<!DOCTYPE html>
<title>Browser CI Failures</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{_FONTS}">
<style>{_CSS}</style>
<div class="page">
  <header>
    <h1>Browser CI Failures</h1>
    <div class="window">{_e(scope)} &middot; main branch, push and scheduled runs</div>
    {short_note}
  </header>

  <details class="stats">
  <summary><b>Statistics</b> <span>{summary.runs} runs &middot; {rate:.2%} failure rate{
        newest_failures
    }</span></summary>
  <div class="inner">
  <p class="lede">What actually failed in the acceptance test matrix, grouped by the error
  it failed with. Read from each run's <code>output.xml</code>; follow an artifact link for
  screenshots, traces and the Playwright log.</p>

  <div class="tiles">
    {_tile(summary.runs, "runs")}
    {_tile(summary.legs, "matrix legs")}
    {_tile(result_count, "test results")}
    {_tile(summary.failures, "failures", critical=summary.failures > 0)}
    {_tile(f"{rate:.2%}", "failure rate")}
    {_tile(len(groups), "test/error groups")}
    {_tile(len(fixtures), "fixture failures")}
    {
        _tile(
            newest.failures,
            "failures in the newest run",
            critical=bool(newest.failures),
        )
        if newest
        else ""
    }
  </div>

{changes_section}
{platform_section}
  </div>
  </details>
{unknown_note}
  <section>
    <h2>Failures</h2>
    {body}
  </section>

{about_section}
  <footer>
    <div>Generated {_e(generated)} by <code>inv ci-report --html</code> from {
        _e(summary.distinct_tests):} distinct tests.</div>
    <div>Proof of concept. No flakiness verdict is implied: whether an error is a flake, a real
    bug or a broken runner is a judgement to make while looking at these numbers.</div>
  </footer>
</div>
"""


def write(report: Report, destination: Path) -> Path:
    """Writes the page for a Report somebody else built.

    It used to build its own, so asking for both Renderings of one Report built
    it twice and `--mark-seen` made that three.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    # ASCII with the rest as numeric character references. Test names and error
    # messages are arbitrary text, and the page cannot declare its own encoding,
    # so anything above ASCII has to survive as an entity rather than as bytes.
    destination.write_text(page(report), encoding="ascii", errors="xmlcharrefreplace")
    return destination
