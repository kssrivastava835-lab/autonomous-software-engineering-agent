from pathlib import PurePosixPath
from typing import Any

from agents.agent_workflow import AgentWorkflow
from agents.workflow_exceptions import WorkflowExecutionError
from agents.workflow_models import ExecutionRequest, ExecutionResult

from workspace.integration_schemas import PatchIntegrationRequest
from workspace.patch_integration import PatchIntegrationManager


class ExecutionCoordinator:
    """Coordinate issue analysis, patch generation and test execution."""

    def __init__(
        self,
        agent_workflow: AgentWorkflow,
        patch_integration_manager: PatchIntegrationManager,
    ) -> None:
        if not callable(getattr(agent_workflow, "run", None)):
            raise TypeError("agent_workflow must provide a callable run method.")

        if not callable(getattr(patch_integration_manager, "execute", None)):
            raise TypeError(
                "patch_integration_manager must provide a callable execute method."
            )

        self.agent_workflow = agent_workflow
        self.patch_integration_manager = patch_integration_manager

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Run the complete autonomous patch execution workflow."""

        if not isinstance(request, ExecutionRequest):
            raise TypeError("request must be an ExecutionRequest.")

        # Stage 1: Analyze issue, retrieve context, plan and generate patches.
        try:
            workflow_result = self.agent_workflow.run(
                issue=request.issue,
                repository_path=request.repository_path,
            )
        except Exception as exc:
            raise WorkflowExecutionError(
                stage="agent_workflow",
                message=f"Issue analysis or code generation failed: {exc}",
            ) from exc

        # Stage 2: Validate and aggregate generated patches.
        try:
            patch_content = self._aggregate_patches(workflow_result.code_generation)
        except Exception as exc:
            raise WorkflowExecutionError(
                stage="patch_aggregation",
                message=f"Generated patches could not be validated: {exc}",
            ) from exc

        if not patch_content.strip():
            raise WorkflowExecutionError(
                stage="patch_validation",
                message="Code generation produced no usable patch.",
            )

        # Stage 3: Build the isolated patch integration request.
        try:
            integration_request = PatchIntegrationRequest(
                repository_path=request.repository_path,
                patch_content=patch_content,
                workspace_id=request.workspace_id,
                patch_id=request.patch_id,
                test_command=request.test_command,
                test_timeout_seconds=request.test_timeout_seconds,
            )
        except Exception as exc:
            raise WorkflowExecutionError(
                stage="integration_request",
                message=f"Invalid patch integration request: {exc}",
            ) from exc

        # Stage 4: Apply patch in an isolated workspace and execute tests.
        try:
            patch_result = self.patch_integration_manager.execute(integration_request)
        except Exception as exc:
            raise WorkflowExecutionError(
                stage="patch_integration",
                message=f"Patch application or test execution failed: {exc}",
            ) from exc

        # Stage 5: Build the structured execution result.
        try:
            return ExecutionResult(
                issue_analysis=workflow_result.issue_analysis,
                retrieval=workflow_result.retrieval,
                implementation_plan=workflow_result.implementation_plan,
                code_generation=workflow_result.code_generation,
                patch_integration=patch_result,
                status=patch_result.test_result.status,
            )
        except Exception as exc:
            raise WorkflowExecutionError(
                stage="result_validation",
                message=f"Unable to construct execution result: {exc}",
            ) from exc

    @staticmethod
    def _normalize_diff_path(path: str) -> str:
        """Validate and normalize a repository-relative Git diff path."""

        if not isinstance(path, str) or not path:
            raise ValueError("Patch contains an empty file path.")

        if path.startswith('"') or path.endswith('"'):
            raise ValueError("Quoted Git paths are not supported.")

        if path == "/dev/null":
            return path

        if path.startswith("a/") or path.startswith("b/"):
            path = path[2:]

        if path.startswith("/") or "\\" in path or "\x00" in path:
            raise ValueError(f"Unsafe patch path: {path}")

        parts = path.split("/")

        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError(f"Unsafe path component: {path}")

        if parts[0].lower() == ".git":
            raise ValueError("Patches cannot modify Git metadata.")

        if any(
            not all(character.isalnum() or character in "._-" for character in part)
            for part in parts
        ):
            raise ValueError(f"Unsupported characters in patch path: {path}")

        return str(PurePosixPath(path))

    @classmethod
    def _validate_diff(
        cls,
        diff: str,
        expected_file_path: str,
    ) -> str:
        """Validate one unified diff before aggregation."""

        if not isinstance(diff, str) or not diff.strip():
            raise ValueError("Patch diff must be a non-empty string.")

        lines = diff.splitlines()

        # Support an optional Git diff header.
        header_index = 1 if lines and lines[0].startswith("diff --git ") else 0

        if len(lines) < header_index + 3:
            raise ValueError("Patch is incomplete.")

        old_header = lines[header_index]
        new_header = lines[header_index + 1]

        if not old_header.startswith("--- ") or not new_header.startswith("+++ "):
            raise ValueError("Invalid unified diff file headers.")

        old_path = old_header[4:].split("\t", maxsplit=1)[0]
        new_path = new_header[4:].split("\t", maxsplit=1)[0]

        normalized_old = cls._normalize_diff_path(old_path)
        normalized_new = cls._normalize_diff_path(new_path)
        normalized_expected = cls._normalize_diff_path(expected_file_path)

        if normalized_old == "/dev/null" and normalized_new == "/dev/null":
            raise ValueError("Patch cannot have two null file paths.")

        actual_path = (
            normalized_new if normalized_old == "/dev/null" else normalized_old
        )

        if actual_path != normalized_expected:
            raise ValueError(
                f"Diff path does not match FilePatch.file_path: "
                f"{actual_path} != {normalized_expected}"
            )

        if (
            normalized_old != "/dev/null"
            and normalized_new != "/dev/null"
            and normalized_old != normalized_new
        ):
            raise ValueError("Renaming files is not supported by this workflow.")

        if not any(line.startswith("@@ ") for line in lines[header_index + 2 :]):
            raise ValueError("Unified diff contains no change hunks.")

        return normalized_expected

    @classmethod
    def _aggregate_patches(cls, code_generation: Any) -> str:
        """Validate and combine generated unified diffs."""

        patches = getattr(code_generation, "patches", None)

        if not isinstance(patches, list):
            raise ValueError("Code generation must contain a patch list.")

        if not patches:
            return ""

        diffs: list[str] = []
        affected_files: set[str] = set()

        for patch in patches:
            diff = getattr(patch, "diff", None)

            # Ignore empty patches. The caller will reject an empty result.
            if isinstance(diff, str) and not diff.strip():
                continue

            file_path = getattr(patch, "file_path", None)

            if not isinstance(file_path, str) or not file_path.strip():
                raise ValueError("Every patch must have a valid file_path.")

            normalized_path = cls._validate_diff(diff, file_path)

            if normalized_path in affected_files:
                raise ValueError(
                    f"Multiple patches target the same file: {normalized_path}"
                )

            affected_files.add(normalized_path)
            diffs.append(diff if diff.endswith("\n") else diff + "\n")

        return "".join(diffs)
