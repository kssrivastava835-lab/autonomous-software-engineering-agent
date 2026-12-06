# sandbox/result_parser.py

"""Parse pytest output into structured execution statistics."""

from __future__ import annotations

import logging
import re

from sandbox.schemas import TestExecutionResult


logger = logging.getLogger(__name__)


class PytestResultParser:
    """Extract pytest summary statistics from execution results."""

    _COUNT_PATTERN = re.compile(
        r"\b(?P<count>\d+)\s+"
        r"(?P<status>passed|failed|skipped)\b",
        re.IGNORECASE,
    )

    _NO_TESTS_PATTERN = re.compile(
        r"\bno tests ran\b",
        re.IGNORECASE,
    )

    _DURATION_PATTERN = re.compile(
        r"\bin\s+\d+(?:\.\d+)?s\b",
        re.IGNORECASE,
    )

    _UNSUPPORTED_COUNT_PATTERN = re.compile(
        r"\b\d+\s+"
        r"(?:errors?|xfailed|xpassed|deselected)\b",
        re.IGNORECASE,
    )

    @classmethod
    def _find_summary_line(cls, output: str) -> str | None:
        """Find the last recognizable pytest summary line."""

        for line in reversed(output.splitlines()):
            stripped = line.strip()

            if not stripped:
                continue

            if cls._NO_TESTS_PATTERN.search(stripped):
                return stripped

            matches = list(cls._COUNT_PATTERN.finditer(stripped))

            if not matches:
                continue

            has_duration = bool(cls._DURATION_PATTERN.search(stripped))

            has_separator = stripped.startswith("=") and stripped.endswith("=")

            if has_duration or has_separator:
                return stripped

        return None

    @classmethod
    def _extract_counts(
        cls,
        summary: str,
    ) -> dict[str, int | None]:
        """Extract passed, failed, skipped and collected counts."""

        counts: dict[str, int | None] = {
            "tests_collected": None,
            "tests_passed": None,
            "tests_failed": None,
            "tests_skipped": None,
        }

        if cls._NO_TESTS_PATTERN.search(summary):
            return {
                "tests_collected": 0,
                "tests_passed": 0,
                "tests_failed": 0,
                "tests_skipped": 0,
            }

        extracted = {
            "passed": 0,
            "failed": 0,
            "skipped": 0,
        }

        found_statuses: set[str] = set()

        for match in cls._COUNT_PATTERN.finditer(summary):
            status = match.group("status").lower()
            count = int(match.group("count"))

            extracted[status] += count
            found_statuses.add(status)

        if not found_statuses:
            return counts

        counts["tests_passed"] = extracted["passed"]
        counts["tests_failed"] = extracted["failed"]
        counts["tests_skipped"] = extracted["skipped"]

        has_unsupported_counts = bool(cls._UNSUPPORTED_COUNT_PATTERN.search(summary))

        if not has_unsupported_counts:
            counts["tests_collected"] = sum(extracted.values())

        return counts

    @classmethod
    def parse(
        cls,
        result: TestExecutionResult,
    ) -> TestExecutionResult:
        """
        Parse pytest output and return an updated execution result.

        The original execution status, exit code, duration,
        stdout, stderr and error message are preserved.
        """

        output = "\n".join(part for part in (result.stdout, result.stderr) if part)

        if not output.strip():
            logger.warning("Cannot parse pytest results: execution output is empty.")
            return result

        summary = cls._find_summary_line(output)

        if summary is None:
            logger.warning("No recognizable pytest summary found.")
            return result

        counts = cls._extract_counts(summary)

        if all(value is None for value in counts.values()):
            logger.warning("No supported pytest counts were extracted.")
            return result

        logger.info(
            "Pytest results parsed: collected=%s, passed=%s, failed=%s, skipped=%s",
            counts["tests_collected"],
            counts["tests_passed"],
            counts["tests_failed"],
            counts["tests_skipped"],
        )

        return result.model_copy(update=counts)
