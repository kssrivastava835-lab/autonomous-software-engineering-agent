# File: sandbox/test_schemas.py

import pytest
from pydantic import ValidationError

from sandbox.schemas import (
    TestExecutionRequest as ExecutionRequest,
    TestExecutionResult as ExecutionResult,
)


def test_request_uses_default_pytest_command():
    request = ExecutionRequest(repository_path="workspace/agent-test-repo")

    assert request.command == ["python", "-m", "pytest", "-q"]
    assert request.timeout_seconds == 300


def test_request_accepts_custom_command():
    request = ExecutionRequest(
        repository_path="workspace/agent-test-repo",
        command=["python", "-m", "pytest", "tests/"],
        timeout_seconds=120,
    )

    assert request.command[-1] == "tests/"
    assert request.timeout_seconds == 120


def test_request_rejects_empty_command():
    with pytest.raises(ValidationError):
        ExecutionRequest(
            repository_path="workspace/agent-test-repo",
            command=[],
        )


def test_request_rejects_empty_command_argument():
    with pytest.raises(ValidationError):
        ExecutionRequest(
            repository_path="workspace/agent-test-repo",
            command=["python", "", "pytest"],
        )


@pytest.mark.parametrize("timeout", [0, -1, 1801])
def test_request_rejects_invalid_timeout(timeout):
    with pytest.raises(ValidationError):
        ExecutionRequest(
            repository_path="workspace/agent-test-repo",
            timeout_seconds=timeout,
        )


def test_request_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        ExecutionRequest(
            repository_path="workspace/agent-test-repo",
            unexpected_field="not allowed",
        )


def test_result_accepts_successful_execution():
    result = ExecutionResult(
        status="passed",
        exit_code=0,
        duration_seconds=2.45,
        stdout="5 passed",
        tests_collected=5,
        tests_passed=5,
        tests_failed=0,
        tests_skipped=0,
    )

    assert result.status == "passed"
    assert result.exit_code == 0
    assert result.tests_passed == 5


def test_result_accepts_failed_execution():
    result = ExecutionResult(
        status="failed",
        exit_code=1,
        duration_seconds=1.2,
        stderr="AssertionError",
        tests_collected=3,
        tests_passed=2,
        tests_failed=1,
    )

    assert result.status == "failed"
    assert result.tests_failed == 1


def test_result_accepts_timeout():
    result = ExecutionResult(
        status="timed_out",
        exit_code=None,
        duration_seconds=300,
        error_message="Execution timed out.",
    )

    assert result.status == "timed_out"


def test_result_rejects_invalid_status():
    with pytest.raises(ValidationError):
        ExecutionResult(
            status="running",
            duration_seconds=1.0,
        )


def test_result_rejects_negative_duration():
    with pytest.raises(ValidationError):
        ExecutionResult(
            status="passed",
            duration_seconds=-1,
        )


def test_result_rejects_negative_test_count():
    with pytest.raises(ValidationError):
        ExecutionResult(
            status="passed",
            duration_seconds=1.0,
            tests_passed=-1,
        )


def test_result_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        ExecutionResult(
            status="passed",
            duration_seconds=1.0,
            unexpected_field="not allowed",
        )


# ======= OUTPUT =======
"""
2. The Environment Header
Plaintext
platform win32 -- Python 3.11.9, pytest-9.2.0, pluggy-1.7.0
plugins: anyio-4.15.1
Core Stack: You are running Windows (win32) with a modern, stable version of Python (3.11.9) and pytest (9.2.0).

Plugins: The presence of anyio strongly implies your Autonomous Agent handles asynchronous operations (async/await) underneath, likely to manage concurrent tasks, network requests, or sandbox execution non-blockingly.

3. The Test Logic Breakdown
The 15 tests are divided into two distinct groups: validating the Request (what the agent asks the sandbox to do) and validating the Result (what the sandbox reports back).

Group A: Validating the "Request" Schema
--These tests ensure that any command sent to your sandbox environment is safe, logical, and well-formed.

--test_request_uses_default_pytest... & accepts_custom_command: Proves the data model correctly handles both a default testing state and dynamic, user-injected commands.

--test_request_rejects_empty_command...: A validation rule is working correctly to prevent the system from attempting to execute blank ("") strings, which would cause sandbox crashes.

--test_request_rejects_invalid_timeout...: These three tests ([0], [-1], [1801]) check the boundary conditions of your timeout mechanism. They verify that the schema blocks illogical time limits (like zero or negative seconds) and excessively long ones (like 1801 seconds, which is over 30 minutes). This prevents runaway processes from hanging your autonomous agent.

--test_request_rejects_unexpected_fields: This ensures "strict mode" is on. If extra, unmapped variables are passed into the request payload, the schema outright rejects them rather than silently ignoring them.

Group B: Validating the "Result" Schema
These tests guarantee that the output generated by the sandbox is correctly structured before your AI agent tries to read it.

--test_result_accepts_successful_execution / failed_execution / timeout: Confirms the schema is capable of parsing the three core states of a software test run.

--test_result_rejects_invalid_status: Ensures the status field only accepts strict literal values (e.g., it blocks a typo like "succes" or an undefined state like "pending").

--test_result_rejects_negative_duration / negative_test_count: It is mathematically impossible for code execution to
take negative time, or for a suite to run negative tests. These checks prove the data model enforces real-world
 logic (value > 0).

---test_result_rejects_unexpected_fields: Similarly prevents garbage data from being injected into the return payload.

4. The Final Verdict
================== 15 passed in 0.15s ==================

Every single boundary check and validation rule behaved perfectly. Furthermore, executing 15 schema
 validation tests in 0.15 seconds means your data models are highly performant. This speed is critical
  for an "Autonomous Software Engineering Agent," which will likely need to validate thousands of these
   input/output schemas rapidly as it loops through coding tasks.;"""
