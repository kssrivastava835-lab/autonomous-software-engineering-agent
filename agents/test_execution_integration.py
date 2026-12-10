import subprocess
import uuid
from pathlib import Path

from agents.agent_workflow import AgentWorkflow
from agents.code_generation_agent import CodeGenerationAgent
from agents.execution_coordinator import ExecutionCoordinator
from agents.issue_analyzer import IssueAnalyzer
from agents.issue_models import IssueInput
from agents.planning_agent import PlanningAgent
from agents.workflow_models import ExecutionRequest

from rag.context_builder import ContextBuilder
from rag.rag_pipeline import RAGPipeline

from workspace.patch_integration import PatchIntegrationManager
from workspace.workspace_manager import WorkspaceManager


class DeterministicRetriever:
    """Provide predictable retrieval results without external embeddings."""

    def retrieve(
        self,
        query,
        top_k=3,
        candidate_k=20,
        where=None,
        rerank=None,
    ):
        return [
            {
                "id": "calculator-integration-chunk",
                "source_code": ("def divide(a, b):\n    return a / b\n"),
                "metadata": {
                    "file_path": "app/calculator.py",
                    "name": "divide",
                    "language": "python",
                },
            }
        ]


def run_git(repository: Path, *arguments: str) -> None:
    """Run a Git command and fail immediately if it fails."""

    subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )


def create_test_repository(repository: Path) -> None:
    """Create a small Git repository for the integration test."""

    (repository / "app").mkdir(parents=True)
    (repository / "tests").mkdir()

    (repository / "app" / "calculator.py").write_text(
        "def divide(a, b):\n    return a / b\n",
        encoding="utf-8",
    )

    (repository / "tests" / "test_calculator.py").write_text(
        "import pytest\n"
        "from app.calculator import divide\n\n"
        "def test_normal_division():\n"
        "    assert divide(10, 2) == 5\n\n"
        "def test_division_by_zero():\n"
        "    with pytest.raises(ValueError, match='Cannot divide by zero'):\n"
        "        divide(10, 0)\n",
        encoding="utf-8",
    )

    run_git(repository, "init")
    run_git(repository, "config", "user.name", "Integration Test")
    run_git(repository, "config", "user.email", "integration@example.com")
    run_git(repository, "add", ".")
    run_git(repository, "commit", "-m", "Initial test repository")


def test_end_to_end_autonomous_patch_execution(tmp_path):
    """Test issue analysis through real Docker-based test execution."""

    repository = tmp_path / "source_repository"
    repository.mkdir()

    create_test_repository(repository)

    original_file = repository / "app" / "calculator.py"
    original_content = original_file.read_text(encoding="utf-8")

    # Build the real RAG pipeline with deterministic retrieval.
    rag_pipeline = RAGPipeline(
        retriever=DeterministicRetriever(),
        context_builder=ContextBuilder(),
    )

    # Build the actual agent workflow.
    agent_workflow = AgentWorkflow(
        issue_analyzer=IssueAnalyzer(),
        rag_pipeline=rag_pipeline,
        planning_agent=PlanningAgent(),
        code_generation_agent=CodeGenerationAgent(),
    )

    workspace_manager = WorkspaceManager(workspace_root=tmp_path / "workspaces")

    patch_integration_manager = PatchIntegrationManager(
        workspace_manager=workspace_manager,
    )

    coordinator = ExecutionCoordinator(
        agent_workflow=agent_workflow,
        patch_integration_manager=patch_integration_manager,
    )

    workspace_id = f"integration-{uuid.uuid4().hex[:12]}"
    patch_id = f"patch-{uuid.uuid4().hex[:12]}"

    request = ExecutionRequest(
        issue=IssueInput(
            title="Fix division by zero in calculator",
            description=(
                "The divide function crashes when the denominator "
                "is zero. It should raise a clear ValueError instead."
            ),
            labels=["bug"],
        ),
        repository_path=repository,
        workspace_id=workspace_id,
        patch_id=patch_id,
        test_command=["python", "-m", "pytest", "-q"],
        test_timeout_seconds=120,
    )

    try:
        result = coordinator.execute(request)

        # Verify the complete workflow result.
        assert result.status == "passed"
        assert result.patch_integration.test_result.status == "passed"
        assert result.patch_integration.test_result.exit_code == 0

        # Verify that the patch was actually applied.
        patched_file = result.patch_integration.workspace_path / "app" / "calculator.py"

        assert patched_file.exists()

        patched_content = patched_file.read_text(encoding="utf-8")

        assert patched_content != original_content
        assert "Cannot divide by zero" in patched_content

        # Verify that the original repository was not modified.
        assert original_file.read_text(encoding="utf-8") == original_content

        git_status = subprocess.run(
            ["git", "-C", str(repository), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        )

        assert git_status.stdout.strip() == ""

        # Verify that Docker tests executed successfully.
        assert "passed" in result.patch_integration.test_result.stdout.lower()

    finally:
        # Remove the disposable workspace after verification.
        workspace_manager.cleanup_workspace(workspace_id)
