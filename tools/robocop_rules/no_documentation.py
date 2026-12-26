"""Robocop rule: tests and user keywords have no [Documentation] (ADR 0018)."""

import re

from robocop.linter.rules import Rule, RuleSeverity, VisitorChecker
from robot.parsing.model import Keyword, TestCase
from robot.parsing.model.statements import Documentation

STATUSCHECKER_EXPECTATION = re.compile(r"(LOG|FAIL|SKIP|PASS)\b")


class NoDocumentationRule(Rule):
    """
    Test case or user keyword with documentation.

    The name explains a test or a user keyword. A detail the name cannot carry goes to a
    short comment. In a test, [Documentation] may hold robotstatuschecker expectations, and
    then every line starts with LOG, FAIL, SKIP or PASS.
    """

    name = "no-documentation"
    rule_id = "BRO01"
    message = "{kind} '{name}' has [Documentation]. Let the name explain it, or use a short comment"
    severity = RuleSeverity.ERROR
    added_in_version = "1.0.0"


class NoDocumentationChecker(VisitorChecker):
    no_documentation: NoDocumentationRule

    def visit_TestCase(self, node: TestCase) -> None:  # noqa: N802
        for documentation in self._documentation(node):
            if not self._has_only_expectations(documentation):
                self._report("Test", node, documentation)

    def visit_Keyword(self, node: Keyword) -> None:  # noqa: N802
        for documentation in self._documentation(node):
            self._report("Keyword", node, documentation)

    @staticmethod
    def _documentation(node: TestCase | Keyword) -> list[Documentation]:
        return [item for item in node.body if isinstance(item, Documentation)]

    @staticmethod
    def _has_only_expectations(documentation: Documentation) -> bool:
        lines = [line.strip() for line in documentation.value.splitlines()]
        lines = [line for line in lines if line.strip(".")]
        return bool(lines) and all(map(STATUSCHECKER_EXPECTATION.match, lines))

    def _report(
        self, kind: str, node: TestCase | Keyword, documentation: Documentation
    ) -> None:
        self.report(
            self.no_documentation, kind=kind, name=node.name, node=documentation
        )
