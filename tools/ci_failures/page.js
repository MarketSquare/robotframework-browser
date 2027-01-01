// What the filters leave of the page, and the counts of it. Every error, failure
// and log is already in the page, escaped; this hides, orders and adds up.
// ASCII only: render_html.py writes anything else as a character reference.
(() => {
  const root = document.querySelector(".failures");
  const list = root.querySelector(".list");
  const filters = document.querySelector(".filters");
  const DAY = 24 * 60 * 60 * 1000;

  const plural = (count, noun) => `${count} ${noun}${count === 1 ? "" : "s"}`;
  const percent = (part, whole) =>
    `${((whole ? part / whole : 0) * 100).toFixed(1)}%`;
  // Failures are in the page newest first.
  const lastDay = (failures) => (failures[0]?.at ?? "").slice(0, 10);
  const total = (values) => values.reduce((sum, value) => sum + value, 0);

  const subjects = [...list.children].map((item) => {
    const panel = document.getElementById(item.dataset.panel);
    const evidence = [...panel.querySelectorAll(".evidence")];
    return {
      item,
      panel,
      errors: [...panel.querySelectorAll(".error-row")],
      details: [...panel.querySelectorAll(".error-detail")],
      failures: [...panel.querySelectorAll(".failure-row")].map(
        (row, index) => ({
          row,
          evidence: evidence[index],
          ...row.dataset,
        }),
      ),
      picked: null,
      shown: null,
    };
  });
  let current = null;

  // Status and platform narrow the failures counted and shown. The other filters
  // only choose which rows are listed, in `matches`.
  function narrow(subject) {
    const { status, platform } = filters.elements;
    const errors = subject.errors.filter(
      (row) => !status.value || row.dataset.status === status.value,
    );
    const ids = new Set(errors.map((row) => row.dataset.error));
    subject.onAnyPlatform = subject.failures.filter((failure) =>
      ids.has(failure.error),
    );
    subject.counted = subject.onAnyPlatform.filter(
      (failure) => !platform.value || failure.platform === platform.value,
    );
    subject.errorsShown = errors.filter(
      (row) => failuresOf(subject, row).length,
    );
    subject.last = subject.counted[0]?.at ?? "";
  }

  function failuresOf(subject, row) {
    return subject.counted.filter(
      (failure) => failure.error === row.dataset.error,
    );
  }

  function matches(subject, cutoff) {
    const { repeated, search } = filters.elements;
    const wanted = search.value.trim().toLowerCase();
    return (
      subject.counted.length > (repeated.checked ? 1 : 0) &&
      subject.last >= cutoff &&
      (subject.item.dataset.search.includes(wanted) ||
        subject.errorsShown.some((row) => row.dataset.search.includes(wanted)))
    );
  }

  function filter() {
    const { days, sort, platform } = filters.elements;
    filters.querySelector(".once").textContent =
      "Hide one-time failures" +
      (platform.value ? ` on ${platform.value}` : "");
    const cutoff = days.value
      ? new Date(new Date(root.dataset.until) - days.value * DAY).toISOString()
      : "";
    for (const subject of subjects) {
      narrow(subject);
      subject.item.hidden = !matches(subject, cutoff);
      const write = (part, text) => {
        subject.item.querySelector(part).textContent = text;
      };
      write(".n", subject.counted.length);
      write(".errors", plural(subject.errorsShown.length, "error"));
      write(".last", lastDay(subject.counted));
    }

    const byCount = (a, b) => b.counted.length - a.counted.length;
    const byLast = (a, b) => b.last.localeCompare(a.last);
    const [first, second] =
      sort.value === "last" ? [byLast, byCount] : [byCount, byLast];
    subjects.sort((a, b) => first(a, b) || second(a, b));
    list.append(...subjects.map((subject) => subject.item));

    const shown = subjects.filter((subject) => !subject.item.hidden);
    const candidates = subjects.filter(
      (subject) => subject.onAnyPlatform.length,
    );
    filters.querySelector(".summary").textContent =
      `${shown.length} of ${candidates.length} tests and suites, ` +
      plural(total(shown.map((subject) => subject.counted.length)), "failure");
    root.querySelector(".nothing").hidden = shown.length > 0;
    open(shown.includes(current) ? current : shown[0]);
  }

  function open(subject) {
    current = subject ?? null;
    for (const other of subjects) {
      other.panel.hidden = other !== current;
      other.item.setAttribute("aria-current", other === current);
    }
    if (current) draw(current);
  }

  function draw(subject) {
    if (!subject.errorsShown.includes(subject.picked)) subject.picked = null;
    const several = subject.errorsShown.length > 1;
    const only = subject.picked ?? (several ? null : subject.errorsShown[0]);
    const visible = only ? failuresOf(subject, only) : subject.counted;
    if (!visible.includes(subject.shown)) subject.shown = visible[0];

    subject.panel.querySelector(".hint").hidden = !several;
    for (const row of subject.errors) {
      row.hidden = !subject.errorsShown.includes(row);
      row.setAttribute("aria-selected", row === subject.picked);
      const failures = failuresOf(subject, row);
      row.querySelector(".n").textContent = failures.length;
      row.querySelector(".date").textContent = lastDay(failures);
    }
    for (const note of subject.panel.querySelectorAll(".every-platform"))
      note.hidden = !filters.elements.platform.value;
    for (const detail of subject.details)
      detail.hidden = detail.dataset.error !== only?.dataset.error;
    for (const failure of subject.failures) {
      failure.row.hidden = !visible.includes(failure);
      failure.row.setAttribute("aria-selected", failure === subject.shown);
      failure.evidence.hidden = failure !== subject.shown;
    }
    subject.panel.querySelector(".tally-of-failures").textContent =
      plural(visible.length, "failure") +
      (subject.picked ? " of the selected error" : "");
    measure(subject);
  }

  function measure(subject) {
    const { unit, firstRan } = subject.panel.dataset;
    const platform = filters.elements.platform.value;
    const bars = [...subject.panel.querySelectorAll(".platform")];
    const chosen = bars.find((bar) => bar.dataset.platform === platform);
    const ran = (chosen ?? subject.panel).dataset.ran;
    const count = subject.counted.length;
    const element = (tag, className, text) =>
      Object.assign(document.createElement(tag), {
        className,
        textContent: text,
      });
    const headline = element("div", "count", count);
    headline.append(element("span", "of", ` / ${ran}`));
    const where = platform ? ` on ${platform}` : "";
    const lines = [
      headline,
      element("div", "rate", `${percent(count, ran)} of ${unit}${where}`),
    ];
    // Only where a re-run moved the denominator; otherwise it is the same number.
    // The Report has no first attempts per platform.
    if (!platform && Number(firstRan) < Number(ran)) {
      const first = total(
        subject.errorsShown.map((row) => Number(row.dataset.first)),
      );
      lines.push(
        element(
          "div",
          "first",
          `${first} / ${firstRan} on first attempts (${percent(first, firstRan)})`,
        ),
      );
    }
    subject.panel.querySelector(".magnitude").replaceChildren(...lines);

    const broke = (bar) =>
      subject.onAnyPlatform.filter(
        (failure) => failure.platform === bar.dataset.platform,
      ).length;
    for (const bar of bars) {
      bar.querySelector(".fill").style.width = percent(
        broke(bar),
        subject.onAnyPlatform.length,
      );
      bar.querySelector(".tally").textContent =
        `${broke(bar)} of ${bar.dataset.ran}`;
    }
    bars.sort((a, b) => broke(b) - broke(a));
    bars[0]?.parentElement.prepend(...bars);
  }

  function choose(target) {
    const row = target.closest("tr");
    if (!row || !current) return;
    if (row.classList.contains("failure-row")) {
      current.shown = current.failures.find((failure) => failure.row === row);
    } else if (current.picked || current.errorsShown.length > 1) {
      current.picked = current.picked === row ? null : row;
      current.shown = null;
    }
    draw(current);
  }

  filters.addEventListener("input", filter);
  filters.addEventListener("submit", (event) => event.preventDefault());
  list.addEventListener("click", (event) => {
    const item = event.target.closest(".item");
    if (!item) return;
    open(subjects.find((subject) => subject.item === item));
    root.querySelector(".detail").scrollTop = 0;
  });
  root.querySelector(".detail").addEventListener("click", (event) => {
    if (!event.target.closest("a")) choose(event.target);
  });
  root.querySelector(".detail").addEventListener("keydown", (event) => {
    if (event.target.tagName !== "TR" || !["Enter", " "].includes(event.key))
      return;
    event.preventDefault();
    choose(event.target);
  });
  filter();
})();
