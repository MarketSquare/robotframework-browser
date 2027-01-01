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
  const total = (values) => values.reduce((sum, value) => sum + value, 0);

  const subjects = [...list.children].map((item) => {
    const panel = document.getElementById(item.dataset.panel);
    const evidence = [...panel.querySelectorAll(".evidence")];
    return {
      item,
      panel,
      errors: [...panel.querySelectorAll(".error-row")],
      about: [...panel.querySelectorAll(".about")],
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

  function matches(subject, cutoff) {
    const { platform, repeated, search } = filters.elements;
    const wanted = search.value.trim().toLowerCase();
    return (
      subject.left.length > 0 &&
      (!platform.value ||
        subject.left.some((failure) => failure.platform === platform.value)) &&
      subject.last >= cutoff &&
      !(repeated.checked && subject.left.length < 2) &&
      (subject.item.dataset.search.includes(wanted) ||
        subject.open.some((row) => row.dataset.search.includes(wanted)))
    );
  }

  function filter() {
    const { status, days, sort } = filters.elements;
    const cutoff = days.value
      ? new Date(new Date(root.dataset.until) - days.value * DAY).toISOString()
      : "";
    for (const subject of subjects) {
      subject.open = subject.errors.filter(
        (row) => !status.value || row.dataset.status === status.value,
      );
      const open = new Set(subject.open.map((row) => row.dataset.error));
      subject.left = subject.failures.filter((failure) =>
        open.has(failure.error),
      );
      subject.last = subject.left[0]?.at ?? "";
      subject.item.hidden = !matches(subject, cutoff);
      subject.item.querySelector(".n").textContent = subject.left.length;
      subject.item.querySelector(".errors").textContent = plural(
        subject.open.length,
        "error",
      );
      subject.item.querySelector(".last").textContent = subject.last.slice(
        0,
        10,
      );
    }

    const byCount = (a, b) => b.left.length - a.left.length;
    const byLast = (a, b) => b.last.localeCompare(a.last);
    const [first, second] =
      sort.value === "last" ? [byLast, byCount] : [byCount, byLast];
    subjects.sort((a, b) => first(a, b) || second(a, b));
    list.append(...subjects.map((subject) => subject.item));

    const shown = subjects.filter((subject) => !subject.item.hidden);
    const candidates = subjects.filter((subject) => subject.open.length);
    filters.querySelector(".summary").textContent =
      `${shown.length} of ${candidates.length} tests and suites, ` +
      plural(total(shown.map((subject) => subject.left.length)), "failure");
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
    if (!subject.open.includes(subject.picked)) subject.picked = null;
    const several = subject.open.length > 1;
    const only = subject.picked ?? (several ? null : subject.open[0]);
    const visible = subject.left.filter(
      (failure) => !only || failure.error === only.dataset.error,
    );
    if (!visible.includes(subject.shown)) subject.shown = visible[0];

    subject.panel.querySelector(".hint").hidden = !several;
    for (const row of subject.errors) {
      row.hidden = !subject.open.includes(row);
      row.setAttribute("aria-selected", row === subject.picked);
    }
    for (const about of subject.about)
      about.hidden = about.dataset.error !== only?.dataset.error;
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
    const { ran, unit, firstRan } = subject.panel.dataset;
    const count = subject.left.length;
    const element = (className, text) =>
      Object.assign(document.createElement("div"), {
        className,
        textContent: text,
      });
    const headline = element("count", count);
    headline.append(
      Object.assign(element("of", ` / ${ran}`), { style: "display: inline" }),
    );
    const lines = [
      headline,
      element("rate", `${percent(count, ran)} of ${unit}`),
    ];
    // Only where a re-run moved the denominator; otherwise it is the same number.
    if (Number(firstRan) < Number(ran)) {
      const first = total(subject.open.map((row) => Number(row.dataset.first)));
      lines.push(
        element(
          "first",
          `${first} / ${firstRan} on first attempts (${percent(first, firstRan)})`,
        ),
      );
    }
    subject.panel.querySelector(".magnitude").replaceChildren(...lines);

    const rows = [...subject.panel.querySelectorAll(".platform")].map((row) => {
      const broke = subject.left.filter(
        (failure) => failure.platform === row.dataset.platform,
      );
      row.querySelector(".fill").style.width = percent(broke.length, count);
      row.querySelector(".tally").textContent =
        `${broke.length} of ${row.dataset.ran}`;
      return { row, broke: broke.length };
    });
    rows.sort((a, b) => b.broke - a.broke);
    rows[0]?.row.parentElement.prepend(...rows.map(({ row }) => row));
  }

  function choose(target) {
    const row = target.closest("tr");
    if (!row || !current) return;
    if (row.classList.contains("failure-row")) {
      current.shown = current.failures.find((failure) => failure.row === row);
    } else if (current.open.length > 1) {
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
