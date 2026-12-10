import pytest
from pydantic import ValidationError

from agents.workflow_models import ExecutionRequest
from agents.issue_models import IssueInput


def test_execution_request_uses_default_test_command(tmp_path):
    request = ExecutionRequest(
        issue=IssueInput(title="Fix division by zero"),
        repository_path=tmp_path,
    )

    assert request.test_command == [
        "python",
        "-m",
        "pytest",
        "-q",
    ]
    assert request.test_timeout_seconds == 300


def test_execution_request_accepts_custom_command(tmp_path):
    request = ExecutionRequest(
        issue=IssueInput(title="Fix calculator"),
        repository_path=tmp_path,
        test_command=["python", "-m", "pytest", "tests/"],
        test_timeout_seconds=120,
    )

    assert request.test_command[-1] == "tests/"
    assert request.test_timeout_seconds == 120


@pytest.mark.parametrize(
    "command",
    [
        [],
        ["python", "", "pytest"],
        ["python", "   ", "pytest"],
    ],
)
def test_execution_request_rejects_invalid_command(tmp_path, command):
    with pytest.raises(ValidationError):
        ExecutionRequest(
            issue=IssueInput(title="Test issue"),
            repository_path=tmp_path,
            test_command=command,
        )


@pytest.mark.parametrize("timeout", [0, -1, 1801, "300"])
def test_execution_request_rejects_invalid_timeout(tmp_path, timeout):
    with pytest.raises(ValidationError):
        ExecutionRequest(
            issue=IssueInput(title="Test issue"),
            repository_path=tmp_path,
            test_timeout_seconds=timeout,
        )


def test_execution_request_rejects_unknown_fields(tmp_path):
    with pytest.raises(ValidationError):
        ExecutionRequest(
            issue=IssueInput(title="Test issue"),
            repository_path=tmp_path,
            unknown_field="unexpected",
        )
