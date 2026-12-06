"""Tests for patch and sandbox integration."""

import subprocess
from unittest.mock import Mock

import pytest

from patches.patch_manager import PatchManager
from sandbox.schemas import TestExecutionResult as ExecutionResult
from workspace.integration_exceptions import PatchIntegrationError
from workspace.integration_schemas import PatchIntegrationRequest
from workspace.patch_integration import PatchIntegrationManager
from workspace.workspace_manager import WorkspaceManager


@pytest.fixture
def sandbox_manager():
    manager = Mock()

    manager.execute.return_value = ExecutionResult(
        status="passed",
        exit_code=0,
        duration_seconds=1.2,
        stdout="5 passed in 1.2s",
        stderr="",
        tests_collected=5,
        tests_passed=5,
        tests_failed=0,
        tests_skipped=0,
    )

    return manager


@pytest.fixture
def integration_manager(tmp_path, sandbox_manager):
    workspace_manager = WorkspaceManager(workspace_root=tmp_path / "workspaces")

    return PatchIntegrationManager(
        workspace_manager=workspace_manager,
        patch_manager=PatchManager(),
        sandbox_manager=sandbox_manager,
    )


@pytest.fixture
def repository(tmp_path):
    repo = tmp_path / "sample-repository"
    repo.mkdir()

    subprocess.run(
        ["git", "init", str(repo)],
        check=True,
        capture_output=True,
    )

    (repo / "app.py").write_text(
        'print("before")\n',
        encoding="utf-8",
    )

    subprocess.run(
        ["git", "-C", str(repo), "add", "app.py"],
        check=True,
        capture_output=True,
    )

    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-m",
            "initial",
        ],
        check=True,
        capture_output=True,
    )

    return repo


@pytest.fixture
def valid_patch():
    return (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1 +1,2 @@\n"
        ' print("before")\n'
        '+print("after")\n'
    )


def test_creates_workspace_applies_patch_and_runs_tests(
    repository,
    integration_manager,
    sandbox_manager,
    valid_patch,
):
    request = PatchIntegrationRequest(
        repository_path=repository,
        workspace_id="integration-success",
        patch_id="patch-success",
        patch_content=valid_patch,
    )

    result = integration_manager.execute(request)

    assert result.status == "completed"
    assert result.test_result.status == "passed"
    assert result.patch_id == "patch-success"
    assert result.affected_files == ["app.py"]
    assert result.workspace_path.exists()

    sandbox_manager.execute.assert_called_once()


def test_original_repository_remains_unchanged(
    repository,
    integration_manager,
    valid_patch,
):
    original_content = (repository / "app.py").read_text(encoding="utf-8")

    request = PatchIntegrationRequest(
        repository_path=repository,
        patch_content=valid_patch,
    )

    integration_manager.execute(request)

    assert (repository / "app.py").read_text(encoding="utf-8") == original_content


def test_failed_tests_preserve_workspace(
    repository,
    integration_manager,
    sandbox_manager,
    valid_patch,
):
    sandbox_manager.execute.return_value = ExecutionResult(
        status="failed",
        exit_code=1,
        duration_seconds=2.0,
        stdout="2 failed, 3 passed",
        stderr="",
        tests_collected=5,
        tests_passed=3,
        tests_failed=2,
        tests_skipped=0,
    )

    request = PatchIntegrationRequest(
        repository_path=repository,
        patch_content=valid_patch,
    )

    result = integration_manager.execute(request)

    assert result.status == "completed"
    assert result.test_result.status == "failed"
    assert result.workspace_path.exists()


def test_sandbox_exception_preserves_workspace(
    repository,
    integration_manager,
    sandbox_manager,
    valid_patch,
):
    sandbox_manager.execute.side_effect = RuntimeError("Sandbox unavailable")

    request = PatchIntegrationRequest(
        repository_path=repository,
        patch_content=valid_patch,
    )

    with pytest.raises(PatchIntegrationError):
        integration_manager.execute(request)

    sandbox_manager.execute.assert_called_once()


def test_rejects_untyped_request(integration_manager):
    with pytest.raises(TypeError):
        integration_manager.execute({"patch_content": "invalid"})


def test_rejects_empty_patch_content(repository):
    with pytest.raises(ValueError):
        PatchIntegrationRequest(
            repository_path=repository,
            patch_content="   ",
        )


def test_timed_out_tests_preserve_workspace(
    repository,
    integration_manager,
    sandbox_manager,
    valid_patch,
):
    sandbox_manager.execute.return_value = ExecutionResult(
        status="timed_out",
        exit_code=None,
        duration_seconds=300.0,
        stdout="",
        stderr="Test execution timed out.",
        error_message="Execution timed out.",
    )

    result = integration_manager.execute(
        PatchIntegrationRequest(
            repository_path=repository,
            patch_content=valid_patch,
        )
    )

    assert result.test_result.status == "timed_out"
    assert result.workspace_path.exists()


def test_error_result_preserves_workspace(
    repository,
    integration_manager,
    sandbox_manager,
    valid_patch,
):
    sandbox_manager.execute.return_value = ExecutionResult(
        status="error",
        exit_code=None,
        duration_seconds=0.5,
        stdout="",
        stderr="Docker execution error.",
        error_message="Docker execution error.",
    )

    result = integration_manager.execute(
        PatchIntegrationRequest(
            repository_path=repository,
            patch_content=valid_patch,
        )
    )

    assert result.test_result.status == "error"
    assert result.workspace_path.exists()


def test_forwards_test_command_and_timeout(
    repository,
    integration_manager,
    sandbox_manager,
    valid_patch,
):
    command = ["python", "-m", "pytest", "-v"]

    integration_manager.execute(
        PatchIntegrationRequest(
            repository_path=repository,
            patch_content=valid_patch,
            test_command=command,
            test_timeout_seconds=120,
        )
    )

    sandbox_request = sandbox_manager.execute.call_args.args[0]

    assert sandbox_request.command == command
    assert sandbox_request.timeout_seconds == 120


def test_patch_failure_cleans_up_workspace(
    repository,
    integration_manager,
):
    request = PatchIntegrationRequest(
        repository_path=repository,
        patch_content="This is not a valid Git patch.",
    )

    with pytest.raises(PatchIntegrationError):
        integration_manager.execute(request)

    workspace_root = integration_manager.workspace_manager.workspace_root

    remaining_workspaces = list(workspace_root.iterdir())

    assert remaining_workspaces == []
