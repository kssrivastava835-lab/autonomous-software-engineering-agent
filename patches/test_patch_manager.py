# patches/test_patch_manager.py

"""Tests for Git-based patch validation and application."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from patches.exceptions import (
    InvalidPatchError,
    PatchApplicationError,
    PatchValidationError,
    UnsafePatchPathError,
)
from patches.patch_manager import PatchManager
from patches.schemas import PatchRequest


@pytest.fixture
def git_workspace(tmp_path: Path) -> Path:
    """Create a temporary Git repository for patch tests."""

    repository = tmp_path / "repository"
    repository.mkdir()

    subprocess.run(
        ["git", "init", str(repository)],
        capture_output=True,
        text=True,
        check=True,
    )

    source_file = repository / "app.py"
    source_file.write_text(
        'def greet():\n    return "Hello"\n',
        encoding="utf-8",
    )

    return repository


@pytest.fixture
def patch_manager() -> PatchManager:
    """Provide a PatchManager instance for tests."""

    return PatchManager(timeout_seconds=10)


@pytest.fixture
def valid_patch() -> str:
    """Provide a valid unified Git diff."""

    return (
        "diff --git a/app.py b/app.py\n"
        "index 1234567..7654321 100644\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def greet():\n"
        '-    return "Hello"\n'
        '+    return "Hello, World!"\n'
    )


def build_request(
    workspace: Path,
    patch_content: str,
    patch_id: str | None = "test_patch_001",
) -> PatchRequest:
    """Build a validated patch request."""

    return PatchRequest(
        workspace_path=workspace,
        patch_content=patch_content,
        patch_id=patch_id,
    )


def test_successful_patch_application(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Verify that a valid patch modifies the intended file."""

    request = build_request(git_workspace, valid_patch)

    result = patch_manager.apply_patch(request)

    updated_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    assert result.status == "applied"
    assert result.patch_id == "test_patch_001"
    assert "Hello, World!" in updated_content
    assert 'Hello"' not in updated_content


def test_affected_files_are_returned(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Verify that affected repository-relative paths are returned."""

    request = build_request(git_workspace, valid_patch)

    result = patch_manager.apply_patch(request)

    assert result.affected_files == ["app.py"]


def test_patch_with_path_traversal_is_rejected(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Reject paths that attempt to escape the workspace."""

    malicious_patch = (
        "diff --git a/../../outside.py b/../../outside.py\n"
        "--- a/../../outside.py\n"
        "+++ b/../../outside.py\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
    )

    request = build_request(git_workspace, malicious_patch)

    with pytest.raises(UnsafePatchPathError):
        patch_manager.apply_patch(request)


def test_absolute_patch_path_is_rejected(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Reject absolute paths in patch headers."""

    malicious_patch = (
        "diff --git a/C:/outside.py b/C:/outside.py\n"
        "--- a/C:/outside.py\n"
        "+++ b/C:/outside.py\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
    )

    request = build_request(git_workspace, malicious_patch)

    with pytest.raises(UnsafePatchPathError):
        patch_manager.apply_patch(request)


def test_malformed_patch_is_rejected(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Reject patch content without supported Git diff headers."""

    request = build_request(
        git_workspace,
        "This is not a valid Git patch.",
    )

    with pytest.raises(InvalidPatchError):
        patch_manager.apply_patch(request)


def test_missing_workspace_is_rejected(
    tmp_path: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Reject a workspace that does not exist."""

    missing_workspace = tmp_path / "missing"

    request = build_request(missing_workspace, valid_patch)

    with pytest.raises(PatchValidationError):
        patch_manager.apply_patch(request)


def test_non_git_directory_is_rejected(
    tmp_path: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Reject directories that are not Git repositories."""

    ordinary_directory = tmp_path / "ordinary"
    ordinary_directory.mkdir()

    request = build_request(ordinary_directory, valid_patch)

    with pytest.raises(PatchValidationError):
        patch_manager.apply_patch(request)


def test_nested_directory_is_not_accepted_as_workspace_root(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Require the actual repository root, not a nested directory."""

    nested_directory = git_workspace / "nested"
    nested_directory.mkdir()

    request = build_request(nested_directory, valid_patch)

    with pytest.raises(PatchValidationError):
        patch_manager.apply_patch(request)


def test_already_applied_patch_is_rejected(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Reject applying the same patch a second time."""

    request = build_request(git_workspace, valid_patch)

    patch_manager.apply_patch(request)

    with pytest.raises(PatchValidationError):
        patch_manager.apply_patch(request)


def test_failed_application_does_not_modify_original_file(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Ensure a patch with an incorrect context does not modify the file."""

    original_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    invalid_context_patch = (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def greet():\n"
        '-    return "Something Different"\n'
        '+    return "Modified"\n'
    )

    request = build_request(
        git_workspace,
        invalid_context_patch,
    )

    with pytest.raises(PatchValidationError):
        patch_manager.apply_patch(request)

    updated_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    assert updated_content == original_content


def test_patch_id_is_generated_when_not_provided(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Generate a patch ID when the request does not supply one."""

    request = build_request(
        git_workspace,
        valid_patch,
        patch_id=None,
    )

    result = patch_manager.apply_patch(request)

    assert result.patch_id
    assert len(result.patch_id) == 32


def test_zero_timeout_is_rejected() -> None:
    """Reject invalid timeout configuration."""

    with pytest.raises(ValueError):
        PatchManager(timeout_seconds=0)


def test_negative_timeout_is_rejected() -> None:
    """Reject negative timeout configuration."""

    with pytest.raises(ValueError):
        PatchManager(timeout_seconds=-1)


# patches/test_patch_manager.py


def test_new_file_creation(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Verify that a patch can create a new repository file."""

    patch = (
        "diff --git a/new_module.py b/new_module.py\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/new_module.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+def calculate():\n"
        "+    return 42\n"
    )

    result = patch_manager.apply_patch(build_request(git_workspace, patch))

    new_file = git_workspace / "new_module.py"

    assert new_file.exists()
    assert "return 42" in new_file.read_text(encoding="utf-8")
    assert "new_module.py" in result.affected_files


def test_file_deletion(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Verify that a patch can delete an existing file."""

    patch = (
        "diff --git a/app.py b/app.py\n"
        "deleted file mode 100644\n"
        "--- a/app.py\n"
        "+++ /dev/null\n"
        "@@ -1,2 +0,0 @@\n"
        "-def greet():\n"
        '-    return "Hello"\n'
    )

    result = patch_manager.apply_patch(build_request(git_workspace, patch))

    assert not (git_workspace / "app.py").exists()
    assert "app.py" in result.affected_files


def test_multiple_file_patch(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Verify that one patch can modify multiple files."""

    second_file = git_workspace / "utils.py"
    second_file.write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    patch = (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def greet():\n"
        '-    return "Hello"\n'
        '+    return "Hello, World!"\n'
        "diff --git a/utils.py b/utils.py\n"
        "--- a/utils.py\n"
        "+++ b/utils.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a + b\n"
        "+    return a + b + 1\n"
    )

    result = patch_manager.apply_patch(build_request(git_workspace, patch))

    app_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    utils_content = second_file.read_text(encoding="utf-8")

    assert "Hello, World!" in app_content
    assert "return a + b + 1" in utils_content
    assert set(result.affected_files) == {"app.py", "utils.py"}


def test_existing_symlink_is_rejected(
    git_workspace: Path,
    patch_manager: PatchManager,
) -> None:
    """Reject patches that reference an existing symbolic link."""

    target_file = git_workspace / "app.py"
    symlink_file = git_workspace / "linked_app.py"

    try:
        symlink_file.symlink_to(target_file)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links are unavailable: {exc}")

    patch = (
        "diff --git a/linked_app.py b/linked_app.py\n"
        "--- a/linked_app.py\n"
        "+++ b/linked_app.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def greet():\n"
        '-    return "Hello"\n'
        '+    return "Modified"\n'
    )

    with pytest.raises(UnsafePatchPathError):
        patch_manager.apply_patch(build_request(git_workspace, patch))

    assert "Hello" in target_file.read_text(encoding="utf-8")


# patches/test_patch_manager.py


def test_unsafe_staging_result_preserves_original_workspace(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that unsafe staging results never modify the original."""

    original_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    original_reject_symlinks = patch_manager._reject_symlinks
    call_count = 0

    def simulate_unsafe_staging(directory: Path) -> None:
        nonlocal call_count
        call_count += 1

        # Calls:
        # 1. Original workspace validation
        # 2. Staging copy validation
        # 3. Post-patch staging validation
        if call_count == 3:
            raise UnsafePatchPathError("Simulated unsafe staging result.")

        original_reject_symlinks(directory)

    monkeypatch.setattr(
        patch_manager,
        "_reject_symlinks",
        simulate_unsafe_staging,
    )

    with pytest.raises(UnsafePatchPathError):
        patch_manager.apply_patch(build_request(git_workspace, valid_patch))

    restored_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    assert restored_content == original_content

    staging_directories = list(
        git_workspace.parent.glob(f".{git_workspace.name}.staging-*")
    )

    assert staging_directories == []

    lock_file = git_workspace.parent / (f".{git_workspace.name}.patch.lock")

    assert not lock_file.exists()


def test_temporary_patch_file_is_removed(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify temporary patch files are removed after execution."""

    import tempfile

    original_named_temporary_file = tempfile.NamedTemporaryFile
    created_files: list[Path] = []

    def tracking_named_temporary_file(*args, **kwargs):
        temporary_file = original_named_temporary_file(
            *args,
            **kwargs,
        )
        created_files.append(Path(temporary_file.name))
        return temporary_file

    monkeypatch.setattr(
        "patches.patch_manager.tempfile.NamedTemporaryFile",
        tracking_named_temporary_file,
    )

    patch_manager.apply_patch(build_request(git_workspace, valid_patch))

    assert len(created_files) == 1
    assert not created_files[0].exists()


# patches/test_patch_manager.py


def test_promotion_failure_restores_original_workspace(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Restore the original workspace if staging promotion fails."""

    from patches.exceptions import PatchPromotionError

    original_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    original_rename = Path.rename

    def fail_staging_promotion(
        path: Path,
        target: Path,
    ) -> Path:
        if ".staging-" in path.name and target == git_workspace:
            raise OSError("Simulated promotion failure.")

        return original_rename(path, target)

    monkeypatch.setattr(
        Path,
        "rename",
        fail_staging_promotion,
    )

    with pytest.raises(PatchPromotionError):
        patch_manager.apply_patch(build_request(git_workspace, valid_patch))

    assert git_workspace.exists()

    restored_content = (git_workspace / "app.py").read_text(encoding="utf-8")

    assert restored_content == original_content

    backup_directories = list(
        git_workspace.parent.glob(f".{git_workspace.name}.backup-*")
    )

    assert backup_directories == []


def test_workspace_lock_prevents_concurrent_patch_operations(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Reject a second operation while the workspace lock is held."""

    from patches.exceptions import PatchPromotionError

    lock_path = patch_manager._acquire_workspace_lock(git_workspace)

    try:
        request = build_request(
            git_workspace,
            valid_patch,
        )

        with pytest.raises(PatchPromotionError):
            patch_manager.apply_patch(request)

    finally:
        patch_manager._release_workspace_lock(lock_path)


def test_staging_preserves_uncommitted_and_untracked_files(
    git_workspace: Path,
    patch_manager: PatchManager,
    valid_patch: str,
) -> None:
    """Preserve customer changes already present in the workspace."""

    modified_content = 'def greet():\n    return "Locally modified"\n'

    (git_workspace / "app.py").write_text(
        modified_content,
        encoding="utf-8",
    )

    untracked_file = git_workspace / "customer_notes.txt"
    untracked_file.write_text(
        "Customer's existing work",
        encoding="utf-8",
    )

    # The patch expects the original content, so use a patch
    # matching the current uncommitted workspace instead.
    patch = (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def greet():\n"
        '-    return "Locally modified"\n'
        '+    return "Updated by agent"\n'
    )

    patch_manager.apply_patch(build_request(git_workspace, patch))

    assert (git_workspace / "app.py").read_text(encoding="utf-8") == (
        'def greet():\n    return "Updated by agent"\n'
    )

    assert untracked_file.read_text(encoding="utf-8") == "Customer's existing work"
