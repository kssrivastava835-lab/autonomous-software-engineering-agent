from pathlib import Path
import difflib

from agents.planning_models import ImplementationPlan, PlanStep
from agents.code_generation_models import (
    FilePatch,
    CodeGenerationResult,
)


class CodeGenerationAgent:
    """Generates proposed code changes from an implementation plan."""

    def generate_patch(
        self,
        plan: ImplementationPlan,
        repository_path: str,
    ) -> CodeGenerationResult:

        # Step 1: Find the source file from the implementation plan.
        source_step = next(
            (
                step
                for step in plan.steps
                if step.action == "modify"
                and step.file_path != "tests/"
                and not step.file_path.startswith("Identify ")
            ),
            None,
        )

        if source_step is None:
            raise ValueError("No valid source file found in the plan.")

        # Step 2: Resolve repository and source file paths.
        repo_root = Path(repository_path).resolve()
        file_path = (repo_root / source_step.file_path).resolve()

        if not file_path.is_relative_to(repo_root):
            raise ValueError("File path is outside the repository.")

        # Step 3: Check whether the source file exists.
        if not file_path.is_file():
            raise FileNotFoundError(f"Source file not found: {file_path}")

        # Step 4: Read original source code.
        original_content = file_path.read_text(encoding="utf-8")

        # Step 5: Generate updated code.
        updated_content = self._generate_updated_code(
            original_content,
            source_step.file_path,
        )

        # Step 6: Generate unified diff.
        diff = "".join(
            difflib.unified_diff(
                original_content.splitlines(keepends=True),
                updated_content.splitlines(keepends=True),
                fromfile=f"a/{source_step.file_path}",
                tofile=f"b/{source_step.file_path}",
            )
        )

        # Step 7: Create structured patch.
        patch = FilePatch(
            file_path=source_step.file_path,
            action="modify",
            original_content=original_content,
            updated_content=updated_content,
            diff=diff,
        )

        # Step 8: Return generation result.
        return CodeGenerationResult(
            summary=f"Generated a proposed change for {source_step.file_path}.",
            patches=[patch],
            warnings=[
                "This is a rule-based example generator.",
                "The original repository file has not been modified.",
                "Review and test the patch before applying it.",
            ],
        )

    def _generate_updated_code(
        self,
        original_content: str,
        file_path: str,
    ) -> str:

        if file_path.replace("\\", "/") != "app/calculator.py":
            raise NotImplementedError(
                "This initial generator only supports app/calculator.py."
            )

        target = "def divide(a,b):\n    return a/b"

        if target not in original_content:
            target = "def divide(a, b):\n    return a / b"

        if target not in original_content:
            raise ValueError("Could not find the expected divide function.")

        replacement = (
            "def divide(a,b):\n"
            "    if b == 0:\n"
            "        raise ValueError('Cannot divide by zero')\n"
            "    return a/b"
        )

        return original_content.replace(target, replacement, 1)


if __name__ == "__main__":
    sample_plan = ImplementationPlan(
        problem_summary="Division by zero causes a crash.",
        steps=[
            PlanStep(
                step_number=1,
                file_path="app/calculator.py",
                action="modify",
                description="Handle division by zero safely.",
            )
        ],
        testing_strategy=[
            "Test division by zero.",
            "Test normal division.",
        ],
        risks=["Ensure existing calculator functionality remains correct."],
    )

    repository = "workspace/agent-test-repo"

    agent = CodeGenerationAgent()

    result = agent.generate_patch(
        plan=sample_plan,
        repository_path=repository,
    )

    print(result.model_dump_json(indent=2))
