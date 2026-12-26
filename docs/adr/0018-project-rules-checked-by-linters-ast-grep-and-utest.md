# Project rules are checked by the built-in linters first, ast-grep for code patterns, `utest/` for introspection

A project rule from `AGENTS.md`, the ADRs or the maintainers' notes that a machine can check
becomes a lint error, so a reviewer or agent does not have to catch it. It goes to the first of
these that can express it:

1. ruff, ESLint or robocop configuration, such as ruff `TID251` banning `time.time`.
2. An ast-grep rule in `ast-grep/rules/` for a code pattern in Python or TypeScript, such as
   `scope_stack[...]` outside its accessors (ADR 0009). `inv lint-ast-grep` runs every rule and
   its fixtures in `ast-grep/rule-tests/`. `# ast-grep-ignore: <rule-id>` on the line above
   suppresses one finding.
3. A custom robocop rule in `tools/robocop_rules/` for a pattern in `.robot` and `.resource`
   files, such as `[Documentation]` in a test. `inv lint-robot` runs `robocop check` on `atest/`
   with the built-in and custom rules, and a finding fails the build. `utest/test_robocop_rules.py`
   tests the rules. `# robocop: off=<rule-name>` suppresses one finding.
4. A pytest in `utest/` when the check needs `Browser` imported: the keyword list, docstrings,
   the `libraries` list.

Prototypes of three rules showed that ast-grep matches structure well (the enclosing class and
function, parameters, the body) but does not resolve imports or follow calls. `import time as t;
t.time()` slips past it, which ruff's `TID251` catches, and "a keyword with a `selector` argument
calls `presenter_mode`" found 30 keywords that delegate to a helper calling it.

## Considered options

- **A pytest in `utest/` walking `ast` for every rule**, the first plan in #5667. Rejected:
  suppression would be our own comment format, it covers Python only, and a failure reads as a
  broken test, not a lint finding.
- **An invoke task with our own parser.** Rejected: all of it would be ours to maintain.
- **Semgrep.** Rejected: does the same job as ast-grep with a much larger install.
- **pylint or flake8 plugins.** Rejected: ruff has no plugin API, so this adds a second Python
  linter for a handful of rules, and TypeScript would still need its own.

## Consequences

- A rule that needs resolved imports stays with ruff, even when ast-grep could match its
  simple cases.
- A robocop upgrade can bring new built-in rules that fail `inv lint-robot`. Each is fixed or
  ignored in `pyproject.toml` in the upgrade's PR.
- Before a rule's PR, the rule is prototyped and run on the real code. Its findings decide
  whether it lands as an error, waits for fixes, or is not linted at all.
