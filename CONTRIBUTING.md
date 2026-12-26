# Development setup

## Source code organization

These are the directories containing source code and tests:

 - `Browser`, contains the Python source code for the actual Robot Framework test library.
 - `node/playwright-wrapper`, contains a wrapper for Playwright that implements the grpc protocol, implemented in TypeScript.
 - `node/dynamic-test-app`, contains a test application used in the acceptance tests, implemented in TypeScript + React.
 - `protobuf`, contains the Protocol Buffer definitions used by the communication between the library and Playwright wrapper.
 - `utest`, unit tests for the Python code.
 - `atest`, acceptance tests written with Robot Framework.

## Development environment

### Gitpod.io Cloud Environment

Gitpod.io is a cloud dev environment.
It can be used with a GitHub account for free for 50h per month.
This should be sufficient for a PR.

To open the browser project in that environment just call gitpod with your development fork url as argument.

`http://gitpod.io/#<your repo>`

i.e. with the original repository: https://gitpod.io/#https://github.com/MarketSquare/robotframework-browser

Wait until the init is done and you can continue reading with chapter `Testing`

### Local Environment
Install Python and nodejs.
- https://www.python.org/downloads/
- https://nodejs.org/

N.B. The minimum Python version is 3.11.

Run `python bootstrap.py` to create a virtual environment with correct dependencies.
After that, make sure to activate the virtual env before running other development commands.

```
python bootstrap.py
source .venv/bin/activate  # On linux and OSX
.venv\Scripts\activate.bat  # On Windows
```

[Invoke](http://www.pyinvoke.org/index.html) is used as a task runner / build tool.

Other dependencies can be installed/updated with `inv deps`. This command installs and updates both Python and nodejs dependencies.
Python dependencies are managed with [uv](https://docs.astral.sh/uv/): the library's own dependencies are in
`[project]` and the development dependencies in `[dependency-groups]` of `pyproject.toml`, and every version is
locked with hashes in `uv.lock`. After changing a dependency in `pyproject.toml`, run `uv lock` and commit both
files. Dependabot keeps `uv.lock` up to date.
After dependencies are installed, run `inv build` to compile node code and gRPC protocol. Also this invoke command will create
Python stub file.

Run `inv -l` to get list of current build commands.

### Coding agent skills

Skills for coding agents live in `.claude/skills/`. Claude Code and GitHub Copilot pick them up from there.

The maintainers also use the general-purpose skills from [mattpocock/skills](https://github.com/mattpocock/skills),
such as `grilling`, `domain-modeling` (the format of the `GLOSSARY.md` files and `docs/adr/`) and `tdd`. They are optional.
Install them in Claude Code with `claude plugin install mattpocock-skills@claude-plugins-official`, or for other
agents with `npx skills@latest add mattpocock/skills`.

## Issues

Every issue gets a GitHub issue type and a value in the GitHub **Priority** field. The release notes show the priority
`Urgent` as `critical`. Do not use labels for the priority. The release notes are
generated with [Rellu](https://github.com/robotframework/rellu) from the issues in the version milestone, and the
issue type decides what is listed:

* **Bug** and **Feature** issues are listed. A change that users must hear about is one of these, also when it
  removes or changes a keyword, an argument or a public `Browser` attribute.
* **Task** issues are left out. Use Task for work users do not need to know about, such as CI or tooling, and for
  work parked for later.

When a discussion changes an issue's scope or a decision in it, update the issue body, as #5109 does with its
"Scope changed" note. The release notes comment is written from the body.

With GitHub CLI 2.104.0 or newer, `gh issue create --type Bug` sets the issue type, and `--parent <number>` makes
the new issue a sub-issue. For an existing issue, set the type in the web UI, or with the GraphQL `updateIssue`
mutation and an id from
`repository(owner: "MarketSquare", name: "robotframework-browser") { issueTypes(first: 10) { nodes { id name } } }`.

### Release notes comments

When you close an issue that needs an explanation in the release notes, add one comment with the `#releasenotes` marker
to it. The comment is copied to the release notes, so it must explain the whole change and also thank the contributors.
Write only one such comment for each issue, and edit it if something changes. Rellu ignores the comments of people who
are not members or collaborators, so a maintainer writes it.

These issues need the comment:
* The priority is `Urgent` or `High`.
* The issue has the `backwards incompatible`, `deprecation` or `acknowledge` label.

If another issue seems to need a comment, its priority is most likely wrong or a label is missing. Fix that first.

How to write the comment:
* Write in ASD-STE100 Simplified Technical English. 25 words per sentence is a target, not a limit.
* Use the terms of the `GLOSSARY.md` files, see [`GLOSSARY-MAP.md`](GLOSSARY-MAP.md).
* Describe only what users see in the public API. Leave internal changes out.
* When the maintainers decided differently from what the issue body says, follow the decision.

## Testing

### Python unit tests
Written with pytest, run with `inv utest`. To run continuously in watch mode use `inv utest-watch`.

### Node.js unit tests
Written with Jest, located in `node/playwright-wrapper/__tests__/`. Run with:
```
inv utest-node                 # run all tests
inv utest-node --coverage      # run with HTML + LCOV coverage report (output: node/coverage/)
```

### Acceptance tests
Written with Robot Framework, run with `inv atest`. To rerun failed tests use `inv atest-failed`.

Do not assert elapsed wall-clock time; it makes tests flaky in CI. To check a timeout, assert the
value Playwright reports in its error, such as `Timeout 1000ms exceeded`. The rules for acceptance
tests are in `.claude/skills/write-robot-tests/SKILL.md`.

To collect Python and Node.js coverage during acceptance tests:
```
inv atest-coverage [--suite <suite>]
```
This builds the wrapper with linked source maps and runs the tests with pabot under `coverage`. Every pabot
worker writes its own `.coverage.*` file. Run `inv utest` first: pytest-cov erases every `.coverage.*` file
when it starts. The Node.js report, HTML plus `lcov.info`, lands in `atest/output/node-coverage-report/`,
with one record per wrapper `.ts` file at the same paths Jest uses. Set `NODE_V8_COVERAGE` to choose where
the raw V8 data goes. The task fails if Node.js does not write its coverage. Node.js coverage is not
collected on Windows.

To run every suite with coverage and merge it into one HTML report, `coverage/html/index.html`:
```
inv coverage
```
It runs `inv utest`, `inv utest-node --coverage` and `inv atest-coverage`, keeps going when one fails, and
then runs `inv coverage-report`, which merges whatever the suites left and lists which ones contributed.
It needs `lcov` (`brew install lcov`, `apt-get install lcov`). The `Coverage` job in CI runs the same
tasks on Linux.

If there are changes on the TypeScript side, run `inv node-build` before executing unit or acceptance tests.
They test the last build of the wrapper and do not rebuild it.

## Running tests in docker container

Docker container builds a clean install package. This can be used to check that a built package works correctly in a clean environment without development dependencies.

1. Build the container `inv docker-tester`
2. Run tests mounted from host machine `inv docker-test`
3. See results in `atest/output`

## Releasing

### Prerequisite
1. Ensure tests and linting pass on CI
1. Check that you have permissions to release on Github and PyPi

### Install dependencies
Ensure generated code and types are up to date with `inv build`

### Check NodeJS version and platform floors
1. Check the NodeJS version we ship is still current by running: `inv node-version-check`.
If it does fail, raise an issue and add it to the milestone, update `version` in
[nodejs_pin.toml](https://github.com/MarketSquare/robotframework-browser/blob/main/nodejs_pin.toml)
, then close the issue once the PR is merged.
1. Check the NodeJS shipped inside BrowserBatteries with `inv node-floor-check`
If it fails, raise an issue and add it to the milestone so the change becomes
visible in the release notes, update the value it names in `nodejs_pin.toml` and
the platform table in `browser_batteries/README.md` to match, then close the
issue once the PR is merged.

The values both checks read live in `nodejs_pin.toml`, so that the daily
[scheduled workflow](https://github.com/MarketSquare/robotframework-browser/blob/main/.github/workflows/on-schedule.yml)
can rewrite them.

Moving to a new **LTS line** is deliberately not automated. It changes which
platforms get a wheel at all, so `inv node-version-check` fails and leaves it to
a person. Run `inv node-pin-bump` by hand to see the derived values, and expect
to update the platform table in `browser_batteries/README.md` too: the distro
names in it cannot be read out of a binary.


### Set version number
Run `inv version $VERSION` to update the version information to both Python
and Node components.

```
export VERSION=<version>
inv version $VERSION
inv build
git add Browser/version.py browser_batteries/pyproject.toml package.json package-lock.json pyproject.toml docker/Dockerfile.latest_release uv.lock
git commit -m "Update version to: $VERSION"
git push
```

### Create current version docs for history
Set `VERSION=<version>`. Version number should match to the milestone to the
[issue tracker](https://github.com/MarketSquare/robotframework-browser/milestones)

Generate the keyword documentation with version number and add the keyword documentation
to the repository main branch.

```
inv docs -v $VERSION
git add docs/versions/Browser-*.html
git commit -m "Add $VERSION keyword documentation to repository."
git push
```

### Generate release notes
The release notes are generated from the issues in the milestone and their [release notes comments](#release-notes-comments).
Rellu needs a GitHub token. With GitHub CLI, use the token of your login:
```
export GITHUB_TOKEN=$(gh auth token)
```
Or create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) with
**MarketSquare** as the resource owner, access to this repository and the **Issues: read** permission. A token owned by
your own account cannot read the Priority field.

Generate the release notes:
```
inv release-notes -w -v $VERSION
```

Then finish the generated file:
* An issue can be in more than one explained section, for example in **Most important enhancements** and in
**Acknowledgements**. Keep it in the section where it fits best and remove it from the others.
* Check that every issue in the explained sections has an explanation. If one is missing or wrong, fix the comment on the issue and generate the file again.

Make sure that issues have correct information:
* All issues should have the issue type and priority set, see [Issues](#issues). Issues with the Task type are
automatically excluded from the release notes.
* Issue priorities should be consistent.
* Issue titles should be informative. Consistency is good here too, but no need to overdo it.

If information needs to be added or edited, its better to edit it in the issue tracker than in the generated release
notes. This allows re-generating the list of issues later if more issues are added.

Add, commit and push:
```
git add docs/releasenotes/Browser-$VERSION.md
git commit -m "Release notes for $VERSION"
git push
```
Update later if necessary.

### Create release
1. [Create Github release](https://github.com/MarketSquare/robotframework-browser/releases/new)
2. Wait that [release build](https://github.com/MarketSquare/robotframework-browser/blob/main/.github/workflows/on-release.yml) completes
3. Check that [Browser PyPi](https://pypi.org/project/robotframework-browser/) looks good.
4. Check that [BrowserBatteries PyPi](https://pypi.org/project/robotframework-browser-batteries/) looks good.
5. Install package from PyPi and test that it works.
6. Wait that Docker build is ready and check that [Docker hub](https://hub.docker.com/r/marketsquare/robotframework-browser/tags) looks good.

### Announce release
Announce new release, at least in Slack and [Forum](https://forum.robotframework.org/t/browser-library-releases/685).

## Code style
Python code style is enforced with ruff (format and check) and types with mypy. CI checks them; run them locally with
`inv lint-python`, or `inv lint-python --fix` to apply the fixes.

JS / TS code style is enforced with prettier and eslint, and types with `tsc`. CI checks them; run them locally with
`inv lint-node`, which also applies the formatting and lint fixes.

Acceptance tests style is enforced with `robocop format` and `robocop check`: `inv lint-robot`, which also applies the
formatting. The project's own robocop rules are in `tools/robocop_rules/`.

To run all linters by one command, use `inv lint`

## Architecture

There are 3 different interfaces that the library is targeting to use in browser automation and testing:

1. User interface: Interactions with DOM elements.
2. Internals of a webapp: State, Cookies, Storage, Methods.
3. Requests & Responses: Interface between a browser and servers.

Python Library <--> [gRPC](https://grpc.io/) <---> [TypeScript](https://www.typescriptlang.org/) and [Playwright](https://playwright.dev/)

## Contributing

When contributing to this repository, please first discuss the change you wish to make via issue,
email, or any other method with the owners of this repository before making a change.

Please note that we have a [Code of Conduct](CODE_OF_CONDUCT.md).  Please familiarise yourself with this document
and follow the code in all your interactions with the project.

This project uses [allcontributors.org](https://allcontributors.org/) bot to list contributors in README.md.
You may interact with the bot by following the [bot usage guide](https://allcontributors.org/docs/en/bot/usage).
