# File: sandbox/test_exceptions.py

import pytest

from sandbox.exceptions import (
    SandboxError,
    SandboxConfigurationError,
    RepositoryValidationError,
    DockerUnavailableError,
    ImageBuildError,
    ContainerStartError,
    ContainerExecutionError,
    ContainerTimeoutError,
    ContainerCleanupError,
)


@pytest.mark.parametrize(
    "exception_type",
    [
        SandboxConfigurationError,
        RepositoryValidationError,
        DockerUnavailableError,
        ImageBuildError,
        ContainerStartError,
        ContainerExecutionError,
        ContainerTimeoutError,
        ContainerCleanupError,
    ],
)
def test_all_exceptions_inherit_from_sandbox_error(exception_type):
    assert issubclass(exception_type, SandboxError)


@pytest.mark.parametrize(
    "exception_type",
    [
        SandboxConfigurationError,
        RepositoryValidationError,
        DockerUnavailableError,
        ImageBuildError,
        ContainerStartError,
        ContainerExecutionError,
        ContainerTimeoutError,
        ContainerCleanupError,
    ],
)
def test_exception_preserves_error_message(exception_type):
    message = "Sandbox operation failed."

    error = exception_type(message)

    assert str(error) == message


def test_sandbox_error_can_be_caught_as_base_exception():
    with pytest.raises(SandboxError):
        raise DockerUnavailableError("Docker daemon unavailable.")


def test_timeout_is_a_container_execution_error():
    assert issubclass(
        ContainerTimeoutError,
        ContainerExecutionError,
    )


def test_timeout_can_be_caught_as_execution_error():
    with pytest.raises(ContainerExecutionError):
        raise ContainerTimeoutError("Test execution exceeded the timeout.")


def test_execution_error_does_not_catch_cleanup_error():
    with pytest.raises(ContainerCleanupError):
        raise ContainerCleanupError("Container cleanup failed.")
