# patches/patch_manager.py

"""Safely validate and apply Git patches using isolated staging copies."""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from patches.exceptions import (
    InvalidPatchError,
    PatchApplicationError,
    PatchPromotionError,
    PatchRollbackError,
    PatchStagingError,
    PatchValidationError,
    UnsafePatchPathError,
)
from patches.schemas import PatchRequest, PatchResult


logger = logging.getLogger(__name__)

GIT_TIMEOUT_SECONDS = 30

SAFE_PATH_PATTERN = re.compile(r"^[A-Za-z0-9._/-]+$")


class PatchManager:
    """Apply patches in staging and promote verified repository copies."""

    def __init__(self, timeout_seconds: int = GIT_TIMEOUT_SECONDS) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")

        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _reject_symlinks(directory: Path) -> None:
        """Reject symbolic links anywhere inside a repository."""

        for current_root, directories, files in os.walk(
            directory,
            followlinks=False,
        ):
            current = Path(current_root)

            for name in directories + files:
                candidate = current / name

                if candidate.is_symlink():
                    raise UnsafePatchPathError(
                        f"Symbolic links are not supported: {candidate}"
                    )

    def validate_workspace(self, workspace_path: Path | str) -> Path:
        """Validate the repository root and reject linked Git worktrees."""

        raw_path = Path(workspace_path).expanduser()

        if raw_path.is_symlink():
            raise UnsafePatchPathError("Workspace cannot be a symbolic link.")

        try:
            resolved_path = raw_path.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise PatchValidationError(
                f"Workspace path cannot be resolved: {exc}"
            ) from exc

        if not resolved_path.is_dir():
            raise PatchValidationError("Workspace must be an existing directory.")

        self._reject_symlinks(resolved_path)

        git_metadata = resolved_path / ".git"

        if not git_metadata.is_dir() or git_metadata.is_symlink():
            raise PatchValidationError(
                "Workspace must contain a local .git directory. "
                "Git linked worktrees are not supported."
            )

        result = self._run_git(
            resolved_path,
            ["rev-parse", "--show-toplevel"],
        )

        if result.returncode != 0:
            raise PatchValidationError("Workspace is not a valid Git repository.")

        try:
            repository_root = Path(result.stdout.strip()).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise PatchValidationError(
                "Unable to resolve Git repository root."
            ) from exc

        if repository_root != resolved_path:
            raise PatchValidationError(
                "Workspace path must be the Git repository root."
            )

        return resolved_path

    @staticmethod
    def _validate_relative_path(file_path: str) -> str:
        """Reject paths that can escape or modify Git metadata."""

        if file_path == "/dev/null":
            return file_path

        if not file_path:
            raise InvalidPatchError("Patch contains an empty file path.")

        if file_path.startswith('"') or file_path.endswith('"'):
            raise UnsafePatchPathError("Quoted Git paths are not supported.")

        if not SAFE_PATH_PATTERN.fullmatch(file_path):
            raise UnsafePatchPathError(f"Unsupported patch path: {file_path}")

        if file_path.startswith("/") or "\\" in file_path:
            raise UnsafePatchPathError(
                f"Absolute or platform-specific path rejected: {file_path}"
            )

        parts = file_path.split("/")

        if any(part in {"", ".", ".."} for part in parts):
            raise UnsafePatchPathError(f"Unsafe path component detected: {file_path}")

        if parts[0].lower() == ".git":
            raise UnsafePatchPathError("Patches cannot modify Git metadata.")

        return file_path

    def validate_patch_paths(
        self,
        patch_content: str,
        workspace_path: Path,
    ) -> list[str]:
        """Extract and validate repository-relative paths."""

        affected_files: set[str] = set()

        for line in patch_content.splitlines():
            if line.startswith("diff --git "):
                match = re.fullmatch(
                    r"diff --git a/(.+) b/(.+)",
                    line,
                )

                if match is None:
                    raise InvalidPatchError("Unsupported or malformed Git diff header.")

                old_path, new_path = match.groups()

                self._validate_relative_path(old_path)
                self._validate_relative_path(new_path)

                affected_files.add(old_path)
                affected_files.add(new_path)

            elif line.startswith("--- ") or line.startswith("+++ "):
                file_path = line[4:].split("\t", maxsplit=1)[0]

                if file_path.startswith("a/"):
                    file_path = file_path[2:]
                elif file_path.startswith("b/"):
                    file_path = file_path[2:]

                self._validate_relative_path(file_path)

                if file_path != "/dev/null":
                    affected_files.add(file_path)

        affected_files.discard("/dev/null")

        if not affected_files:
            raise InvalidPatchError("No supported file paths were found in the patch.")

        for relative_path in affected_files:
            current = workspace_path

            for part in relative_path.split("/"):
                current = current / part

                if current.is_symlink():
                    raise UnsafePatchPathError(
                        f"Patch references a symbolic link: {relative_path}"
                    )

        return sorted(affected_files)

    def _run_git(
        self,
        workspace_path: Path,
        arguments: list[str],
    ) -> subprocess.CompletedProcess[str]:
        """Run Git without a shell and enforce a timeout."""

        try:
            return subprocess.run(
                ["git", "-C", str(workspace_path), *arguments],
                capture_output=True,
                text=True,
                check=False,
                timeout=self.timeout_seconds,
                shell=False,
            )
        except FileNotFoundError as exc:
            raise PatchApplicationError("Git executable was not found.") from exc
        except subprocess.TimeoutExpired as exc:
            raise PatchApplicationError(
                "Git command exceeded its execution timeout."
            ) from exc

    def check_patch(
        self,
        workspace_path: Path,
        patch_file: Path,
    ) -> None:
        """Check patch applicability without modifying the repository."""

        result = self._run_git(
            workspace_path,
            ["apply", "--check", str(patch_file)],
        )

        if result.returncode != 0:
            details = result.stderr.strip() or result.stdout.strip()

            raise PatchValidationError(f"Git rejected the patch: {details}")

    def _acquire_workspace_lock(self, workspace_path: Path) -> Path:
        """Acquire an exclusive lock for a workspace promotion."""

        lock_path = workspace_path.parent / (f".{workspace_path.name}.patch.lock")

        try:
            descriptor = os.open(
                lock_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as exc:
            raise PatchPromotionError(
                "Another patch operation is already using this workspace."
            ) from exc
        except OSError as exc:
            raise PatchPromotionError(
                f"Unable to acquire workspace lock: {exc}"
            ) from exc

        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as lock_file:
                lock_file.write(str(os.getpid()))
        except OSError as exc:
            lock_path.unlink(missing_ok=True)
            raise PatchPromotionError(
                f"Unable to initialize workspace lock: {exc}"
            ) from exc

        return lock_path

    @staticmethod
    def _release_workspace_lock(lock_path: Path) -> None:
        """Release the workspace lock."""

        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Unable to release workspace lock: %s",
                lock_path,
            )

    def _create_staging_copy(
        self,
        workspace_path: Path,
    ) -> Path:
        """Create a full temporary sibling copy of the repository."""

        staging_path: Path | None = None

        try:
            staging_path = Path(
                tempfile.mkdtemp(
                    prefix=f".{workspace_path.name}.staging-",
                    dir=workspace_path.parent,
                )
            )

            staging_path.rmdir()

            shutil.copytree(
                workspace_path,
                staging_path,
                symlinks=False,
            )

            self._reject_symlinks(staging_path)

            return staging_path

        except Exception as exc:
            if staging_path is not None and staging_path.exists():
                try:
                    shutil.rmtree(staging_path)
                except OSError:
                    logger.exception(
                        "Unable to remove failed staging directory: %s",
                        staging_path,
                    )

            if isinstance(exc, UnsafePatchPathError):
                raise

            raise PatchStagingError(f"Unable to create staging copy: {exc}") from exc

    def _promote_staging_copy(
        self,
        workspace_path: Path,
        staging_path: Path,
    ) -> None:
        """Replace the workspace with verified staging, retaining recovery."""

        backup_path = workspace_path.parent / (
            f".{workspace_path.name}.backup-{uuid.uuid4().hex}"
        )

        original_moved = False

        try:
            workspace_path.rename(backup_path)
            original_moved = True

            try:
                staging_path.rename(workspace_path)
            except OSError as promotion_error:
                try:
                    backup_path.rename(workspace_path)
                    original_moved = False
                except OSError as recovery_error:
                    raise PatchRollbackError(
                        "Promotion failed and the original workspace "
                        f"could not be restored. Backup retained at "
                        f"{backup_path}. Recovery error: {recovery_error}"
                    ) from promotion_error

                raise PatchPromotionError(
                    f"Unable to promote staging copy: {promotion_error}"
                ) from promotion_error

            try:
                shutil.rmtree(backup_path)
            except OSError:
                # The promoted workspace is already in place.
                # Keep the backup for manual recovery.
                logger.exception(
                    "Patch promoted, but backup cleanup failed: %s",
                    backup_path,
                )

        except (PatchPromotionError, PatchRollbackError):
            raise

        except OSError as exc:
            if original_moved and backup_path.exists():
                try:
                    if not workspace_path.exists():
                        backup_path.rename(workspace_path)
                except OSError as recovery_error:
                    raise PatchRollbackError(
                        "Workspace promotion failed and recovery also failed. "
                        f"Backup retained at {backup_path}: {recovery_error}"
                    ) from exc

            raise PatchPromotionError(f"Unable to promote staging copy: {exc}") from exc

    def apply_patch(self, request: PatchRequest) -> PatchResult:
        """Apply a patch in staging and promote only after verification."""

        workspace_path = self.validate_workspace(request.workspace_path)

        affected_files = self.validate_patch_paths(
            request.patch_content,
            workspace_path,
        )

        patch_id = request.patch_id or uuid.uuid4().hex

        lock_path = self._acquire_workspace_lock(workspace_path)
        staging_path: Path | None = None
        patch_file_path: Path | None = None

        try:
            staging_path = self._create_staging_copy(workspace_path)

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".patch",
                delete=False,
                newline="\n",
            ) as patch_file:
                patch_file.write(request.patch_content)
                patch_file_path = Path(patch_file.name)

            self.check_patch(staging_path, patch_file_path)

            result = self._run_git(
                staging_path,
                ["apply", str(patch_file_path)],
            )

            if result.returncode != 0:
                details = result.stderr.strip() or result.stdout.strip()

                raise PatchApplicationError(f"Git could not apply the patch: {details}")

            self._reject_symlinks(staging_path)

            self._promote_staging_copy(
                workspace_path,
                staging_path,
            )

            staging_path = None

            logger.info(
                "Patch %s successfully promoted to workspace %s",
                patch_id,
                workspace_path,
            )

            return PatchResult(
                patch_id=patch_id,
                workspace_path=workspace_path,
                status="applied",
                affected_files=affected_files,
                message="Patch validated, applied in staging, and promoted.",
            )

        finally:
            if patch_file_path is not None:
                try:
                    patch_file_path.unlink(missing_ok=True)
                except OSError:
                    logger.exception(
                        "Unable to remove temporary patch file: %s",
                        patch_file_path,
                    )

            if staging_path is not None and staging_path.exists():
                try:
                    shutil.rmtree(staging_path)
                except OSError:
                    logger.exception(
                        "Unable to remove staging directory: %s",
                        staging_path,
                    )

            self._release_workspace_lock(lock_path)
