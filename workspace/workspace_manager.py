"""Create, validate, and clean up isolated repository workspaces."""

from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import uuid
from pathlib import Path
from types import TracebackType
from typing import Callable

from sandbox.exceptions import RepositoryValidationError

from workspace.exceptions import (
    InvalidRepositoryError,
    UnsafeWorkspacePathError,
    WorkspaceAlreadyExistsError,
    WorkspaceCleanupError,
    WorkspaceCreationError,
)
from workspace.schemas import WorkspaceRequest, WorkspaceResult


logger = logging.getLogger(__name__)

WORKSPACE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")


class WorkspaceManager:
    """Manage isolated copies of source repositories."""

    def __init__(
        self,
        workspace_root: Path | str | None = None,
    ) -> None:
        """Initialize the manager with a dedicated workspace directory."""

        if workspace_root is None:
            workspace_root = Path(__file__).resolve().parent.parent / "workspaces"

        self.workspace_root = Path(workspace_root).expanduser()

        try:
            self.workspace_root.mkdir(parents=True, exist_ok=True)
            self.workspace_root = self.workspace_root.resolve(strict=True)
        except OSError as exc:
            raise WorkspaceCreationError(
                f"Unable to initialize workspace root: {exc}"
            ) from exc

        if not self.workspace_root.is_dir():
            raise WorkspaceCreationError("Workspace root must be a directory.")

    @staticmethod
    def _validate_workspace_id(workspace_id: str) -> str:
        """Validate a workspace identifier before using it in a path."""

        if not WORKSPACE_ID_PATTERN.fullmatch(workspace_id):
            raise UnsafeWorkspacePathError("Workspace ID contains invalid characters.")

        return workspace_id

    @staticmethod
    def _reject_symlinks(directory: Path) -> None:
        """Reject symbolic links without following them."""

        for current_root, directories, files in os.walk(
            directory,
            followlinks=False,
        ):
            current_path = Path(current_root)

            for name in directories + files:
                candidate = current_path / name

                if candidate.is_symlink():
                    raise UnsafeWorkspacePathError(
                        f"Symbolic links are not allowed: {candidate}"
                    )

    @staticmethod
    def _handle_readonly_file(
        function: Callable[..., object],
        path: str,
        exc_info: tuple[
            type[BaseException],
            BaseException,
            TracebackType | None,
        ],
    ) -> None:
        """Retry filesystem deletion after clearing read-only permissions."""

        error = exc_info[1]

        if not isinstance(error, PermissionError):
            raise error

        try:
            os.chmod(
                path,
                stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC,
            )
            function(path)

        except OSError:
            logger.exception(
                "Unable to remove filesystem entry after permission retry: %s",
                path,
            )
            raise

    def validate_repository(
        self,
        repository_path: Path | str,
    ) -> Path:
        """Resolve and validate the source repository."""

        raw_path = Path(repository_path).expanduser()

        if raw_path.is_symlink():
            raise UnsafeWorkspacePathError(
                "Source repository cannot be a symbolic link."
            )

        try:
            resolved_path = raw_path.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise InvalidRepositoryError(
                f"Repository path does not exist or cannot be resolved: {exc}"
            ) from exc

        if not resolved_path.is_dir():
            raise InvalidRepositoryError("Source repository must be a directory.")

        self._reject_symlinks(resolved_path)

        return resolved_path

    def validate_workspace_path(
        self,
        workspace_path: Path | str,
    ) -> Path:
        """Ensure a workspace is a direct child of the managed root."""

        candidate = Path(workspace_path)

        if not candidate.is_absolute():
            candidate = self.workspace_root / candidate

        try:
            resolved_path = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise UnsafeWorkspacePathError(
                f"Unable to resolve workspace path: {exc}"
            ) from exc

        if resolved_path.parent != self.workspace_root:
            raise UnsafeWorkspacePathError(
                "Workspace path must be a direct child of the "
                "configured workspace root."
            )

        if resolved_path == self.workspace_root:
            raise UnsafeWorkspacePathError(
                "The workspace root itself cannot be used as a workspace."
            )

        return resolved_path

    def create_workspace(
        self,
        request: WorkspaceRequest,
    ) -> WorkspaceResult:
        """Create an isolated copy of the requested repository."""

        source_path = self.validate_repository(request.repository_path)

        workspace_id = request.workspace_id or uuid.uuid4().hex
        self._validate_workspace_id(workspace_id)

        workspace_path = self.validate_workspace_path(workspace_id)

        try:
            # Atomically reserve the workspace directory.
            workspace_path.mkdir(exist_ok=False)

        except FileExistsError as exc:
            raise WorkspaceAlreadyExistsError(
                f"Workspace '{workspace_id}' already exists."
            ) from exc

        except OSError as exc:
            raise WorkspaceCreationError(
                f"Unable to reserve workspace directory: {exc}"
            ) from exc

        try:
            # Preserve symlinks during copying so they can be rejected
            # without following links outside the repository.
            shutil.copytree(
                source_path,
                workspace_path,
                dirs_exist_ok=True,
                symlinks=True,
                ignore=shutil.ignore_patterns(
                    "__pycache__",
                    ".pytest_cache",
                ),
            )

            # Validate the copied workspace as well.
            self._reject_symlinks(workspace_path)

            logger.info(
                "Workspace '%s' created successfully at %s",
                workspace_id,
                workspace_path,
            )

            return WorkspaceResult(
                workspace_id=workspace_id,
                source_repository_path=source_path,
                workspace_path=workspace_path,
                status="created",
            )

        except Exception as exc:
            # Remove a partially created workspace.
            try:
                if workspace_path.exists():
                    shutil.rmtree(
                        workspace_path,
                        onerror=self._handle_readonly_file,
                    )
            except OSError:
                logger.exception(
                    "Failed to clean up partially created workspace: %s",
                    workspace_path,
                )

            if isinstance(
                exc,
                (WorkspaceCreationError, UnsafeWorkspacePathError),
            ):
                raise

            raise WorkspaceCreationError(
                f"Unable to create workspace '{workspace_id}': {exc}"
            ) from exc

    def cleanup_workspace(self, workspace_id: str) -> None:
        """Remove a workspace owned by this manager."""

        self._validate_workspace_id(workspace_id)

        workspace_path = self.validate_workspace_path(workspace_id)

        if workspace_path.is_symlink():
            raise UnsafeWorkspacePathError("Refusing to clean up a symbolic link.")

        if not workspace_path.exists():
            logger.info(
                "Workspace '%s' does not exist; nothing to clean up.",
                workspace_id,
            )
            return

        if not workspace_path.is_dir():
            raise WorkspaceCleanupError("Workspace path is not a directory.")

        try:
            shutil.rmtree(
                workspace_path,
                onerror=self._handle_readonly_file,
            )

            logger.info(
                "Workspace '%s' cleaned up successfully.",
                workspace_id,
            )

        except OSError as exc:
            raise WorkspaceCleanupError(
                f"Unable to clean up workspace '{workspace_id}': {exc}"
            ) from exc
