# workspace/test_workspace_manager.py

"""Unit tests for WorkspaceManager."""

from pathlib import Path
from pydantic import ValidationError
import pytest

from workspace.exceptions import (
    InvalidRepositoryError,
    UnsafeWorkspacePathError,
    WorkspaceAlreadyExistsError,
    WorkspaceCleanupError,
    WorkspaceCreationError,
)
from workspace.schemas import WorkspaceRequest
from workspace.workspace_manager import WorkspaceManager
from workspace import workspace_manager as manager_module


@pytest.fixture
def source_repository(tmp_path: Path) -> Path:
    """Create a sample source repository for testing."""

    repository = tmp_path / "source_repo"
    repository.mkdir()

    (repository / "app.py").write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    tests_directory = repository / "tests"
    tests_directory.mkdir()

    (tests_directory / "test_app.py").write_text(
        "def test_example():\n    assert 1 + 1 == 2\n",
        encoding="utf-8",
    )

    return repository


@pytest.fixture
def manager(tmp_path: Path) -> WorkspaceManager:
    """Create a WorkspaceManager with an isolated temporary root."""

    return WorkspaceManager(workspace_root=tmp_path / "workspaces")


def test_successful_workspace_creation(
    manager: WorkspaceManager,
    source_repository: Path,
) -> None:
    """Verify that a repository is copied into a new workspace."""

    request = WorkspaceRequest(
        repository_path=source_repository,
        workspace_id="workspace_001",
    )

    result = manager.create_workspace(request)

    assert result.status == "created"
    assert result.workspace_id == "workspace_001"
    assert result.workspace_path.is_dir()

    assert (result.workspace_path / "app.py").is_file()
    assert (result.workspace_path / "tests" / "test_app.py").is_file()


def test_missing_repository_is_rejected(
    manager: WorkspaceManager,
    tmp_path: Path,
) -> None:
    """Verify that a nonexistent source repository is rejected."""

    request = WorkspaceRequest(
        repository_path=tmp_path / "missing_repository",
    )

    with pytest.raises(InvalidRepositoryError):
        manager.create_workspace(request)


def test_file_instead_of_directory_is_rejected(
    manager: WorkspaceManager,
    tmp_path: Path,
) -> None:
    """Verify that a file cannot be used as a repository."""

    file_path = tmp_path / "app.py"
    file_path.write_text("print('hello')", encoding="utf-8")

    request = WorkspaceRequest(repository_path=file_path)

    with pytest.raises(InvalidRepositoryError):
        manager.create_workspace(request)


def test_duplicate_workspace_id_is_rejected(
    manager: WorkspaceManager,
    source_repository: Path,
) -> None:
    """Verify that an existing workspace is not overwritten."""

    request = WorkspaceRequest(
        repository_path=source_repository,
        workspace_id="duplicate_workspace",
    )

    first_result = manager.create_workspace(request)

    with pytest.raises(WorkspaceAlreadyExistsError):
        manager.create_workspace(request)

    assert first_result.workspace_path.is_dir()


def test_unsafe_workspace_id_is_rejected_by_schema(
    source_repository: Path,
) -> None:
    """Verify that Pydantic rejects unsafe workspace IDs."""

    with pytest.raises(ValidationError):
        WorkspaceRequest(
            repository_path=source_repository,
            workspace_id="../outside",
        )


def test_manager_rejects_unsafe_workspace_id(
    manager: WorkspaceManager,
    source_repository: Path,
) -> None:
    """Verify manager-level validation also rejects unsafe IDs."""

    # Deliberately bypass Pydantic validation to test
    # WorkspaceManager's independent security check.
    request = WorkspaceRequest.model_construct(
        repository_path=source_repository,
        workspace_id="../outside",
    )

    with pytest.raises(UnsafeWorkspacePathError):
        manager.create_workspace(request)


def test_workspace_path_traversal_is_rejected(
    manager: WorkspaceManager,
) -> None:
    """Verify that paths outside the workspace root are rejected."""

    unsafe_path = manager.workspace_root / ".." / "outside"

    with pytest.raises(UnsafeWorkspacePathError):
        manager.validate_workspace_path(unsafe_path)


def test_symlink_in_repository_is_rejected(
    manager: WorkspaceManager,
    source_repository: Path,
    tmp_path: Path,
) -> None:
    """Verify that symbolic links inside a source repository are rejected."""

    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("private data", encoding="utf-8")

    link_path = source_repository / "external_link"

    try:
        link_path.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic link creation is not supported.")

    with pytest.raises(UnsafeWorkspacePathError):
        manager.validate_repository(source_repository)


def test_successful_workspace_cleanup(
    manager: WorkspaceManager,
    source_repository: Path,
) -> None:
    """Verify that a created workspace can be removed."""

    result = manager.create_workspace(
        WorkspaceRequest(
            repository_path=source_repository,
            workspace_id="cleanup_workspace",
        )
    )

    manager.cleanup_workspace(result.workspace_id)

    assert not result.workspace_path.exists()


def test_cleanup_of_missing_workspace_is_safe(
    manager: WorkspaceManager,
) -> None:
    """Verify that cleaning up a nonexistent workspace is harmless."""

    manager.cleanup_workspace("missing_workspace")


def test_original_repository_remains_unchanged(
    manager: WorkspaceManager,
    source_repository: Path,
) -> None:
    """Verify that workspace modifications do not affect source files."""

    original_file = source_repository / "app.py"
    original_content = original_file.read_text(encoding="utf-8")

    result = manager.create_workspace(
        WorkspaceRequest(
            repository_path=source_repository,
            workspace_id="isolated_workspace",
        )
    )

    copied_file = result.workspace_path / "app.py"

    copied_file.write_text(
        "print('modified inside workspace')",
        encoding="utf-8",
    )

    assert original_file.read_text(encoding="utf-8") == original_content
    assert copied_file.read_text(encoding="utf-8") != original_content


def test_partial_workspace_is_removed_after_copy_failure(
    manager: WorkspaceManager,
    source_repository: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that a failed copy does not leave a partial workspace."""

    def failing_copytree(*args, **kwargs):
        raise OSError("Simulated copy failure")

    monkeypatch.setattr(
        manager_module.shutil,
        "copytree",
        failing_copytree,
    )

    with pytest.raises(WorkspaceCreationError):
        manager.create_workspace(
            WorkspaceRequest(
                repository_path=source_repository,
                workspace_id="failed_workspace",
            )
        )

    expected_path = manager.workspace_root / "failed_workspace"

    assert not expected_path.exists()


def test_workspace_id_is_generated_automatically(
    manager: WorkspaceManager,
    source_repository: Path,
) -> None:
    """Verify that a workspace ID is generated when none is supplied."""

    result = manager.create_workspace(
        WorkspaceRequest(repository_path=source_repository)
    )

    assert result.workspace_id
    assert result.workspace_path.is_dir()
    assert result.workspace_path.name == result.workspace_id


def test_cleanup_failure_is_reported(
    manager: WorkspaceManager,
    source_repository: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that filesystem cleanup failures are reported."""

    result = manager.create_workspace(
        WorkspaceRequest(
            repository_path=source_repository,
            workspace_id="cleanup_failure_workspace",
        )
    )

    def failing_rmtree(path, *args, **kwargs):
        raise OSError("Simulated cleanup failure")

    monkeypatch.setattr(
        manager_module.shutil,
        "rmtree",
        failing_rmtree,
    )

    with pytest.raises(WorkspaceCleanupError):
        manager.cleanup_workspace(result.workspace_id)
