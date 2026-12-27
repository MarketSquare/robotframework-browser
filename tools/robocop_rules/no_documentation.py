"""Robocop rule: suites, resource files, tests and user keywords have no documentation (ADR 0018)."""

import re
from pathlib import Path

from robocop.linter.rules import Rule, RuleSeverity, VisitorChecker
from robot.parsing.model import Keyword, SettingSection, TestCase
from robot.parsing.model.statements import Documentation

STATUSCHECKER_EXPECTATION = re.compile(r"(LOG|FAIL|SKIP|PASS)\b")


class NoDocumentationRule(Rule):
    """
    Suite, resource file, test case or user keyword with documentation.

    The name and the assertions explain a test or a user keyword. In a test, [Documentation]
    may hold robotstatuschecker expectations, and then every line starts with LOG, FAIL, SKIP
    or PASS.

    A suite or resource file may need a reason that concerns the whole file. Suppress the rule on
    the line above Documentation, inside the Settings section.
    """

    name = "no-documentation"
    rule_id = "BRO01"
    message = "{kind} '{name}' has documentation. Remove it, or let the name and the assertions tell it"
    severity = RuleSeverity.ERROR
    added_in_version = "1.0.0"


class NoDocumentationChecker(VisitorChecker):
    no_documentation: NoDocumentationRule

    def visit_SettingSection(self, node: SettingSection) -> None:  # noqa: N802
        path = Path(self.source_file.path)
        kind = "Resource file" if path.suffix == ".resource" else "Suite"
        for documentation in self._documentation(node):
            self._report(kind, path.name, documentation)

    def visit_TestCase(self, node: TestCase) -> None:  # noqa: N802
        for documentation in self._documentation(node):
            if not self._has_only_expectations(documentation):
                self._report("Test", node.name, documentation)

    def visit_Keyword(self, node: Keyword) -> None:  # noqa: N802
        for documentation in self._documentation(node):
            self._report("Keyword", node.name, documentation)

    @staticmethod
    def _documentation(
        node: SettingSection | TestCase | Keyword,
    ) -> list[Documentation]:
        return [item for item in node.body if isinstance(item, Documentation)]

    @staticmethod
    def _has_only_expectations(documentation: Documentation) -> bool:
        lines = [line.strip() for line in documentation.value.splitlines()]
        lines = [line for line in lines if line.strip(".")]
        return bool(lines) and all(map(STATUSCHECKER_EXPECTATION.match, lines))

    def _report(self, kind: str, name: str, documentation: Documentation) -> None:
        self.report(self.no_documentation, kind=kind, name=name, node=documentation)
