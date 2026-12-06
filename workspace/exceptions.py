# workspace/exceptions.py

"""Custom exceptions for isolated workspace management."""


class WorkspaceError(Exception):
    """Base exception for all workspace-related errors."""


class InvalidRepositoryError(WorkspaceError):
    """Raised when the source repository is invalid or inaccessible."""


class UnsafeWorkspacePathError(WorkspaceError):
    """Raised when a workspace path violates security boundaries."""


class WorkspaceCreationError(WorkspaceError):
    """Raised when an isolated workspace cannot be created."""


class WorkspaceCleanupError(WorkspaceError):
    """Raised when a workspace cannot be cleaned up."""


class WorkspaceAlreadyExistsError(WorkspaceError):
    """Raised when the requested workspace identifier already exists."""
