# File: sandbox/exceptions.py

"""Domain-specific exceptions for the Docker sandbox."""


class SandboxError(Exception):
    """Base exception for all Docker sandbox errors."""


class SandboxConfigurationError(SandboxError):
    """Raised when sandbox configuration is invalid."""


class RepositoryValidationError(SandboxError):
    """Raised when a repository path is invalid or unsafe."""


class DockerUnavailableError(SandboxError):
    """Raised when the Docker daemon cannot be reached."""


class ImageBuildError(SandboxError):
    """Raised when the sandbox Docker image cannot be built."""


class ContainerStartError(SandboxError):
    """Raised when a sandbox container cannot be started."""


class ContainerExecutionError(SandboxError):
    """Raised when a command fails during container execution."""


class ContainerTimeoutError(ContainerExecutionError):
    """Raised when container execution exceeds its time limit."""


class ContainerCleanupError(SandboxError):
    """Raised when a sandbox container cannot be cleaned up."""
