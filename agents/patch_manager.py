from pathlib import Path
import shutil

from agents.code_generation_models import FilePatch


class PatchManager:
    """Safely applies proposed code patches to repository files."""

    def apply_patch(
        self,
        repository_path: str,
        patch: FilePatch,
    ) -> str:

        # Step 1: Resolve repository path.
        repo_root = Path(repository_path).resolve()

        if not repo_root.is_dir():
            raise NotADirectoryError(
                f"Repository does not exist: {repo_root}"
            )

        # Step 2: Resolve target file path.
        target_path = (repo_root / patch.file_path).resolve()

        if not target_path.is_relative_to(repo_root):
            raise ValueError("Patch path is outside the repository.")

        # Step 3: Validate patch content.
        if patch.action in ("create", "modify"):
            if patch.updated_content is None:
                raise ValueError("Updated content is required.")

        if patch.action in ("modify", "delete"):
            if patch.original_content is None:
                raise ValueError("Original content is required.")

        # Step 4: Handle file creation.
        if patch.action == "create":

            if target_path.exists():
                raise FileExistsError(
                    f"File already exists: {target_path}"
                )

            target_path.parent.mkdir(parents=True, exist_ok=True)

            target_path.write_text(
                patch.updated_content,
                encoding="utf-8",
            )

            return f"File created successfully: {patch.file_path}"

        # Step 5: Check target file.
        if not target_path.is_file():
            raise FileNotFoundError(
                f"Target file not found: {target_path}"
            )

        # Step 6: Read current content.
        current_content = target_path.read_text(encoding="utf-8")

        # Step 7: Check for outdated patches.
        if current_content != patch.original_content:
            raise ValueError(
                "Patch rejected: original file has changed."
            )

        # Step 8: Create backup.
        backup_path = target_path.with_name(
            target_path.name + ".bak"
        )

        if backup_path.exists():
            raise FileExistsError(
                f"Backup already exists: {backup_path}"
            )

        shutil.copy2(target_path, backup_path)

        # Step 9: Modify the file.
        if patch.action == "modify":

            temporary_path = target_path.with_name(
                target_path.name + ".tmp"
            )

            try:
                temporary_path.write_text(
                    patch.updated_content,
                    encoding="utf-8",
                )

                temporary_path.replace(target_path)

            finally:
                if temporary_path.exists():
                    temporary_path.unlink()

            return (
                f"File modified successfully: {patch.file_path}\n"
                f"Backup created: {backup_path.name}"
            )

        # Step 10: Delete the file.
        if patch.action == "delete":

            target_path.unlink()

            return (
                f"File deleted successfully: {patch.file_path}\n"
                f"Backup created: {backup_path.name}"
            )

        raise ValueError(f"Unsupported patch action: {patch.action}")