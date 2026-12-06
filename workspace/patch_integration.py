"""Coordinate workspace creation, patch application, and test execution."""

from __future__ import annotations

import logging

from patches.patch_manager import PatchManager
from patches.schemas import PatchRequest

from sandbox.sandbox_manager import SandboxManager
from sandbox.schemas import TestExecutionRequest

from workspace.integration_exceptions import (
    PatchIntegrationCleanupError,
    PatchIntegrationError,
)
from workspace.integration_schemas import (
    PatchIntegrationRequest,
    PatchIntegrationResult,
)
from workspace.schemas import WorkspaceRequest
from workspace.workspace_manager import WorkspaceManager

logger = logging.getLogger(__name__)


class PatchIntegrationManager:
    """Coordinate isolated patch application and sandbox test execution."""

    def __init__(
        self,
        workspace_manager: WorkspaceManager | None = None,
        patch_manager: PatchManager | None = None,
        sandbox_manager: SandboxManager | None = None,
    ) -> None:
        self.workspace_manager = (
            workspace_manager if workspace_manager is not None else WorkspaceManager()
        )
        self.patch_manager = (
            patch_manager if patch_manager is not None else PatchManager()
        )
        self.sandbox_manager = (
            sandbox_manager if sandbox_manager is not None else SandboxManager()
        )

    def execute(
        self,
        request: PatchIntegrationRequest,
    ) -> PatchIntegrationResult:
        """Apply a patch in isolation and execute its tests."""

        if not isinstance(request, PatchIntegrationRequest):
            raise TypeError("request must be a PatchIntegrationRequest instance.")

        workspace = self.workspace_manager.create_workspace(
            WorkspaceRequest(
                repository_path=request.repository_path,
                workspace_id=request.workspace_id,
            )
        )

        try:
            # Step 1: Apply the patch to the isolated workspace.
            patch_result = self.patch_manager.apply_patch(
                PatchRequest(
                    workspace_path=workspace.workspace_path,
                    patch_content=request.patch_content,
                    patch_id=request.patch_id,
                )
            )

        except Exception as exc:
            logger.exception(
                "Patch application failed for workspace %s",
                workspace.workspace_id,
            )

            self._cleanup_after_patch_failure(workspace, exc)

            raise PatchIntegrationError(f"Patch integration failed: {exc}") from exc

        # Step 2: Execute tests against the patched workspace.
        # Test failures are results, not patch-application failures.
        try:
            test_result = self.sandbox_manager.execute(
                TestExecutionRequest(
                    repository_path=workspace.workspace_path,
                    command=request.test_command,
                    timeout_seconds=request.test_timeout_seconds,
                )
            )

        except Exception as exc:
            logger.exception(
                "Sandbox execution failed for workspace %s",
                workspace.workspace_id,
            )

            # Preserve the workspace for investigation.
            raise PatchIntegrationError(
                "Patch was applied, but sandbox execution failed. "
                f"Workspace retained at {workspace.workspace_path}. "
                f"Cause: {exc}"
            ) from exc

        logger.info(
            "Patch integration completed for workspace %s. Test status: %s",
            workspace.workspace_id,
            test_result.status,
        )

        return PatchIntegrationResult(
            workspace_id=workspace.workspace_id,
            workspace_path=workspace.workspace_path,
            patch_id=patch_result.patch_id,
            affected_files=patch_result.affected_files,
            test_result=test_result,
            status="completed",
            message=(
                "Patch applied and test execution completed. "
                f"Test status: {test_result.status}."
            ),
        )

    def _cleanup_after_patch_failure(
        self,
        workspace,
        original_error: Exception,
    ) -> None:
        """Clean up a workspace when patch application fails."""

        try:
            self.workspace_manager.cleanup_workspace(workspace.workspace_id)

        except Exception as cleanup_error:
            logger.exception(
                "Workspace cleanup failed for %s",
                workspace.workspace_id,
            )

            raise PatchIntegrationCleanupError(
                "Patch application failed and workspace cleanup also "
                "failed. Workspace retained at "
                f"{workspace.workspace_path}. "
                f"Original error: {original_error}"
            ) from cleanup_error
