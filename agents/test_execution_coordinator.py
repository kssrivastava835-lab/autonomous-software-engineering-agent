from types import SimpleNamespace

import pytest

from agents.agent_workflow import AgentWorkflow
from agents.code_generation_models import CodeGenerationResult, FilePatch
from agents.execution_coordinator import ExecutionCoordinator
from agents.issue_models import IssueAnalysis, IssueInput
from agents.planning_models import ImplementationPlan, PlanStep
from agents.workflow_exceptions import WorkflowExecutionError
from agents.workflow_models import ExecutionRequest

from rag.context_builder import BuiltContext
from rag.rag_pipeline import RAGResult

from sandbox.schemas import (
    TestExecutionResult as SandboxTestExecutionResult,
)

from workspace.integration_schemas import (
    PatchIntegrationRequest,
    PatchIntegrationResult,
)
from workspace.patch_integration import PatchIntegrationManager


class FakeAgentWorkflow(AgentWorkflow):
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    def run(self, issue, repository_path):
        if self.error:
            raise self.error

        return self.result


class FakePatchIntegrationManager(PatchIntegrationManager):
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.received_request = None

    def execute(self, request):
        self.received_request = request

        if self.error:
            raise self.error

        return self.result


def create_valid_diff(file_path, old="old", new="new"):
    """Create a valid single-file unified Git diff."""

    return (
        f"diff --git a/{file_path} b/{file_path}\n"
        f"--- a/{file_path}\n"
        f"+++ b/{file_path}\n"
        "@@ -1 +1 @@\n"
        f"-{old}\n"
        f"+{new}\n"
    )


def create_workflow_result(diffs=None, file_paths=None):
    if diffs is None:
        file_paths = ["app/file_0.py"]
        diffs = [create_valid_diff("app/file_0.py")]

    if file_paths is None:
        file_paths = [f"file_{index}.py" for index in range(len(diffs))]

    if len(file_paths) != len(diffs):
        raise ValueError("Each diff must have a corresponding file path.")

    return SimpleNamespace(
        issue_analysis=IssueAnalysis(
            title="Fix calculator",
            problem="Division by zero is not handled.",
        ),
        retrieval=RAGResult(
            query="calculator division",
            results=(),
            context=BuiltContext(
                text="",
                document_count=0,
                character_count=0,
                truncated=False,
            ),
        ),
        implementation_plan=ImplementationPlan(
            problem_summary="Fix division by zero.",
            steps=[
                PlanStep(
                    step_number=1,
                    file_path="app/calculator.py",
                    action="modify",
                    description="Add zero division validation.",
                )
            ],
        ),
        code_generation=CodeGenerationResult(
            summary="Generated calculator patch.",
            patches=[
                FilePatch(
                    file_path=file_path,
                    action="modify",
                    diff=diff,
                )
                for file_path, diff in zip(file_paths, diffs)
            ],
        ),
    )


def create_patch_result(tmp_path, status="passed"):
    return PatchIntegrationResult(
        workspace_id="test-workspace",
        workspace_path=tmp_path,
        patch_id="test-patch",
        affected_files=["app/calculator.py"],
        test_result=SandboxTestExecutionResult(
            status=status,
            exit_code=0 if status == "passed" else 1,
            duration_seconds=1.5,
            stdout="2 passed",
            stderr="",
        ),
        message="Patch integration completed.",
    )


def create_coordinator(
    tmp_path,
    diffs=None,
    file_paths=None,
    status="passed",
    workflow_error=None,
    integration_error=None,
):
    workflow = FakeAgentWorkflow(
        result=create_workflow_result(diffs, file_paths),
        error=workflow_error,
    )

    integration = FakePatchIntegrationManager(
        result=create_patch_result(tmp_path, status),
        error=integration_error,
    )

    coordinator = ExecutionCoordinator(
        workflow,
        integration,
    )

    request = ExecutionRequest(
        issue=IssueInput(title="Fix calculator"),
        repository_path=tmp_path,
    )

    return coordinator, integration, request


def test_successful_execution_returns_structured_result(tmp_path):
    coordinator, integration, request = create_coordinator(tmp_path)

    result = coordinator.execute(request)

    assert result.status == "passed"
    assert result.issue_analysis.title == "Fix calculator"
    assert result.patch_integration.test_result.status == "passed"
    assert integration.received_request is not None


def test_multiple_patches_are_aggregated(tmp_path):
    file_paths = ["file1.py", "file2.py"]

    diffs = [
        create_valid_diff("file1.py", "first", "change1"),
        create_valid_diff("file2.py", "second", "change2"),
    ]

    coordinator, integration, request = create_coordinator(
        tmp_path,
        diffs=diffs,
        file_paths=file_paths,
    )

    coordinator.execute(request)

    assert integration.received_request.patch_content == "".join(diffs)


def test_empty_patch_is_rejected_before_integration(tmp_path):
    coordinator, integration, request = create_coordinator(
        tmp_path,
        diffs=["", "   "],
        file_paths=["file1.py", "file2.py"],
    )

    with pytest.raises(WorkflowExecutionError) as exc:
        coordinator.execute(request)

    assert exc.value.stage == "patch_validation"
    assert integration.received_request is None


def test_malformed_diff_is_rejected(tmp_path):
    coordinator, integration, request = create_coordinator(
        tmp_path,
        diffs=["diff --git a/file1.py b/file1.py\n+change\n"],
        file_paths=["file1.py"],
    )

    with pytest.raises(WorkflowExecutionError) as exc:
        coordinator.execute(request)

    assert exc.value.stage == "patch_aggregation"
    assert integration.received_request is None


def test_duplicate_file_targets_are_rejected(tmp_path):
    coordinator, integration, request = create_coordinator(
        tmp_path,
        diffs=[
            create_valid_diff("file1.py", "old1", "new1"),
            create_valid_diff("file1.py", "old2", "new2"),
        ],
        file_paths=["file1.py", "file1.py"],
    )

    with pytest.raises(WorkflowExecutionError) as exc:
        coordinator.execute(request)

    assert exc.value.stage == "patch_aggregation"
    assert "same file" in str(exc.value).lower()
    assert integration.received_request is None


def test_agent_workflow_failure_is_wrapped(tmp_path):
    coordinator, _, request = create_coordinator(
        tmp_path,
        workflow_error=RuntimeError("Analysis failed"),
    )

    with pytest.raises(WorkflowExecutionError) as exc:
        coordinator.execute(request)

    assert exc.value.stage == "agent_workflow"
    assert isinstance(exc.value.__cause__, RuntimeError)


def test_patch_integration_failure_is_wrapped(tmp_path):
    coordinator, _, request = create_coordinator(
        tmp_path,
        integration_error=RuntimeError("Docker unavailable"),
    )

    with pytest.raises(WorkflowExecutionError) as exc:
        coordinator.execute(request)

    assert exc.value.stage == "patch_integration"
    assert isinstance(exc.value.__cause__, RuntimeError)


@pytest.mark.parametrize(
    "status",
    ["passed", "failed", "timed_out", "error"],
)
def test_test_execution_status_is_preserved(tmp_path, status):
    coordinator, _, request = create_coordinator(
        tmp_path,
        status=status,
    )

    result = coordinator.execute(request)

    assert result.status == status
    assert result.patch_integration.test_result.status == status


def test_integration_request_receives_execution_settings(tmp_path):
    coordinator, integration, request = create_coordinator(tmp_path)

    request.test_command = [
        "python",
        "-m",
        "pytest",
        "tests/",
    ]
    request.test_timeout_seconds = 120

    coordinator.execute(request)

    integration_request = integration.received_request

    assert isinstance(integration_request, PatchIntegrationRequest)
    assert integration_request.test_command == request.test_command
    assert integration_request.test_timeout_seconds == request.test_timeout_seconds
