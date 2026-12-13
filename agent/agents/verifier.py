"""Mechanical verification. It does not claim that generated text is factually correct."""

from agent.core import Problem
from agent.core.security import check_text
from agent.tools import Outcome


class Verifier:
    checks = {
        "numeric",
        "counted",
        "extract",
        "persisted",
        "queried",
        "syntax",
        "digest",
        "isolated",
        "sources",
        "json",
        "response",
        "schema",
        "project",
        "read",
    }

    def review(self, result: Outcome):
        if (
            not isinstance(result.text, str)
            or not result.text.strip()
            or len(result.text) > 110000
            or result.check not in self.checks
        ):
            raise Problem("verification_failed", 422)
        if result.check in {"digest", "persisted", "project"} and result.evidence is None:
            raise Problem("verification_failed", 422)
        if result.evidence is not None and result.evidence[0] != result.evidence[1]:
            raise Problem("verification_failed", 422)
        check_text(result.text)
        return result.check
