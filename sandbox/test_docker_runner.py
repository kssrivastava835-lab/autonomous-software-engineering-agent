# sandbox/test_docker_runner.py

"""Unit tests for the DockerRunner."""

from unittest.mock import MagicMock

import pytest
from docker.errors import DockerException, ImageNotFound
from requests.exceptions import Timeout as RequestTimeout

from sandbox.docker_runner import DockerRunner
from sandbox.exceptions import (
    ContainerCleanupError,
    ContainerStartError,
    DockerUnavailableError,
    ImageBuildError,
    RepositoryValidationError,
)
# sandbox/test_docker_runner.py

from sandbox.schemas import TestExecutionRequest as RequestSchema


@pytest.fixture
def docker_setup(tmp_path):
    """Create a mocked Docker client and a valid repository."""

    client = MagicMock()
    client.ping.return_value = True
    client.images.get.return_value = MagicMock()

    container = MagicMock()
    container.wait.return_value = {"StatusCode": 0}
    container.logs.return_value = b"5 passed"

    client.containers.run.return_value = container

    runner = DockerRunner(client=client)

    request = RequestSchema(
        repository_path=tmp_path,
        command=["python", "-m", "pytest", "-q"],
        timeout_seconds=5,
    )

    return runner, client, container, request


# ---------------------------------------------------------
# 1. Repository validation
# ---------------------------------------------------------


def test_valid_repository(docker_setup):
    runner, _, _, request = docker_setup

    result = runner._validate_repository(request.repository_path)

    assert result.exists()
    assert result.is_dir()


def test_missing_repository_is_rejected(docker_setup, tmp_path):
    runner, _, _, _ = docker_setup

    missing_path = tmp_path / "missing-repository"

    with pytest.raises(RepositoryValidationError):
        runner._validate_repository(missing_path)


def test_file_path_is_rejected(docker_setup, tmp_path):
    runner, _, _, _ = docker_setup

    file_path = tmp_path / "not_a_repository.py"
    file_path.write_text("print('hello')", encoding="utf-8")

    with pytest.raises(RepositoryValidationError):
        runner._validate_repository(file_path)


# ---------------------------------------------------------
# 2. Docker connection and image validation
# ---------------------------------------------------------


def test_docker_unavailable(docker_setup):
    runner, client, _, request = docker_setup

    client.ping.side_effect = DockerException("Docker daemon unavailable")

    with pytest.raises(DockerUnavailableError):
        runner.run(request)

    client.containers.run.assert_not_called()


def test_missing_docker_image(docker_setup):
    runner, client, _, request = docker_setup

    client.images.get.side_effect = ImageNotFound("Image not found")

    with pytest.raises(ImageBuildError):
        runner.run(request)

    client.containers.run.assert_not_called()


# ---------------------------------------------------------
# 3. Container startup
# ---------------------------------------------------------


def test_container_start_failure(docker_setup):
    runner, client, _, request = docker_setup

    client.containers.run.side_effect = DockerException("Container startup failed")

    with pytest.raises(ContainerStartError):
        runner.run(request)


# ---------------------------------------------------------
# 4. Successful and failed execution
# ---------------------------------------------------------


def test_successful_execution(docker_setup):
    runner, _, container, request = docker_setup

    container.wait.return_value = {"StatusCode": 0}
    container.logs.side_effect = [
        b"5 passed",
        b"",
    ]

    result = runner.run(request)

    assert result.status == "passed"
    assert result.exit_code == 0
    assert result.stdout == "5 passed"
    assert result.stderr == ""
    assert result.duration_seconds >= 0

    container.remove.assert_called_once_with(force=True)


def test_failed_execution(docker_setup):
    runner, _, container, request = docker_setup

    container.wait.return_value = {"StatusCode": 1}
    container.logs.side_effect = [
        b"2 passed, 1 failed",
        b"",
    ]

    result = runner.run(request)

    assert result.status == "failed"
    assert result.exit_code == 1
    assert "1 failed" in result.stdout

    container.remove.assert_called_once_with(force=True)


# ---------------------------------------------------------
# 5. Timeout handling
# ---------------------------------------------------------


def test_execution_timeout(docker_setup):
    runner, _, container, request = docker_setup

    container.wait.side_effect = RequestTimeout("Execution timed out")
    container.logs.side_effect = [
        b"Tests started",
        b"",
    ]

    result = runner.run(request)

    assert result.status == "timed_out"
    assert result.error_message is not None
    assert "5 seconds" in result.error_message

    container.kill.assert_called_once()
    container.remove.assert_called_once_with(force=True)


# ---------------------------------------------------------
# 6. Docker execution error
# ---------------------------------------------------------


def test_docker_execution_error(docker_setup):
    runner, _, container, request = docker_setup

    container.wait.side_effect = DockerException("Docker execution failed")

    result = runner.run(request)

    assert result.status == "error"
    assert "Docker execution error" in result.error_message

    container.remove.assert_called_once_with(force=True)


# ---------------------------------------------------------
# 7. Security configuration
# ---------------------------------------------------------


def test_container_security_configuration(docker_setup):
    runner, client, _, request = docker_setup

    runner.run(request)

    kwargs = client.containers.run.call_args.kwargs

    assert kwargs["user"] == "10001:10001"
    assert kwargs["network_disabled"] is True
    assert kwargs["mem_limit"] == "512m"
    assert kwargs["nano_cpus"] == 1_000_000_000
    assert kwargs["pids_limit"] == 128
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["security_opt"] == ["no-new-privileges:true"]
    assert kwargs["read_only"] is True

    mount = kwargs["volumes"][str(request.repository_path.resolve())]

    assert mount["bind"] == "/workspace"
    assert mount["mode"] == "ro"


# ---------------------------------------------------------
# 8. Cleanup failure
# ---------------------------------------------------------


def test_cleanup_failure_is_reported(docker_setup):
    runner, _, container, request = docker_setup

    container.remove.side_effect = DockerException("Unable to remove container")

    with pytest.raises(ContainerCleanupError):
        runner.run(request)

