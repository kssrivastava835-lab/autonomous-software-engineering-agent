# sandbox/test_result_parser.py

"""Unit tests for PytestResultParser."""

import pytest

from sandbox.result_parser import PytestResultParser
from sandbox.schemas import TestExecutionResult as ExecutionResult


@pytest.fixture
def parser():
    return PytestResultParser

 
def make_result(
    stdout="",
    stderr="",
    status="passed",
    exit_code=0,
):
    """Create a sample Docker execution result."""

    return ExecutionResult(
        status=status,
        exit_code=exit_code,
        duration_seconds=2.5,
        stdout=stdout,
        stderr=stderr,
    )


# ---------------------------------------------------------
# 1. Successful test execution
# ---------------------------------------------------------


def test_all_tests_passed(parser):
    result = make_result(stdout="5 passed in 0.25s")

    parsed = parser.parse(result)

    assert parsed.tests_collected == 5
    assert parsed.tests_passed == 5
    assert parsed.tests_failed == 0
    assert parsed.tests_skipped == 0


# ---------------------------------------------------------
# 2. Mixed test results
# ---------------------------------------------------------


def test_mixed_test_results(parser):
    result = make_result(
        stdout="3 passed, 2 failed, 1 skipped in 2.45s",
        status="failed",
        exit_code=1,
    )

    parsed = parser.parse(result)

    assert parsed.tests_collected == 6
    assert parsed.tests_passed == 3
    assert parsed.tests_failed == 2
    assert parsed.tests_skipped == 1


# ---------------------------------------------------------
# 3. No tests collected
# ---------------------------------------------------------


def test_no_tests_collected(parser):
    result = make_result(
        stdout="no tests ran in 0.01s",
        status="failed",
        exit_code=5,
    )

    parsed = parser.parse(result)

    assert parsed.tests_collected == 0
    assert parsed.tests_passed == 0
    assert parsed.tests_failed == 0
    assert parsed.tests_skipped == 0


# ---------------------------------------------------------
# 4. Empty output
# ---------------------------------------------------------


def test_empty_output(parser):
    result = make_result()

    parsed = parser.parse(result)

    assert parsed is result
    assert parsed.tests_collected is None
    assert parsed.tests_passed is None
    assert parsed.tests_failed is None
    assert parsed.tests_skipped is None


# ---------------------------------------------------------
# 5. Malformed output
# ---------------------------------------------------------


def test_malformed_output(parser):
    result = make_result(stdout="Something went wrong. No pytest summary here.")

    parsed = parser.parse(result)

    assert parsed is result
    assert parsed.tests_collected is None


# ---------------------------------------------------------
# 6. Unsupported pytest outcomes
# ---------------------------------------------------------


def test_unsupported_outcomes(parser):
    result = make_result(stdout="1 passed, 2 xfailed in 0.10s")

    parsed = parser.parse(result)

    assert parsed.tests_passed == 1
    assert parsed.tests_failed == 0
    assert parsed.tests_skipped == 0

    # Total is unknown because xfailed is not represented
    # by our current result schema.
    assert parsed.tests_collected is None


# ---------------------------------------------------------
# 7. Warnings alongside test results
# ---------------------------------------------------------


def test_warnings_do_not_affect_test_count(parser):
    result = make_result(stdout="2 passed, 1 warning in 0.20s")

    parsed = parser.parse(result)

    assert parsed.tests_collected == 2
    assert parsed.tests_passed == 2
    assert parsed.tests_failed == 0
    assert parsed.tests_skipped == 0


# ---------------------------------------------------------
# 8. Summary in stderr
# ---------------------------------------------------------


def test_summary_in_stderr(parser):
    result = make_result(
        stderr="1 failed, 2 passed in 0.30s",
        status="failed",
        exit_code=1,
    )

    parsed = parser.parse(result)

    assert parsed.tests_collected == 3
    assert parsed.tests_passed == 2
    assert parsed.tests_failed == 1


# ---------------------------------------------------------
# 9. Preserve original execution information
# ---------------------------------------------------------


def test_execution_information_is_preserved(parser):
    result = make_result(
        stdout="4 passed in 0.40s",
        stderr="sample stderr",
        status="passed",
        exit_code=0,
    )

    parsed = parser.parse(result)

    assert parsed.status == result.status
    assert parsed.exit_code == result.exit_code
    assert parsed.duration_seconds == result.duration_seconds
    assert parsed.stdout == result.stdout
    assert parsed.stderr == result.stderr
    assert parsed.error_message == result.error_message


# ---------------------------------------------------------
# 10. Existing failed status is not overwritten
# ---------------------------------------------------------


def test_parser_does_not_change_execution_status(parser):
    result = make_result(
        stdout="3 passed in 0.20s",
        status="failed",
        exit_code=1,
    )

    parsed = parser.parse(result)

    assert parsed.status == "failed"
    assert parsed.exit_code == 1
    assert parsed.tests_passed == 3
