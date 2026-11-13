from pathlib import Path

from agents.planning_models import ImplementationPlan, PlanStep
from agents.code_generation_agent import CodeGenerationAgent
from agents.patch_manager import PatchManager


PROJECT_ROOT = Path(__file__).resolve().parent

REPOSITORY_PATH = PROJECT_ROOT / "workspace" / "agent-test-repo"


def create_sample_plan() -> ImplementationPlan:
    return ImplementationPlan(
        problem_summary="Division by zero causes a crash.",
        steps=[
            PlanStep(
                step_number=1,
                file_path="app/calculator.py",
                action="modify",
                description="Handle division by zero safely.",
            ),
        ],
        testing_strategy=[
            "Test division by zero.",
            "Test normal division.",
        ],
        risks=[
            "Preserve existing calculator functionality.",
        ],
    )


def main() -> None:

    if not REPOSITORY_PATH.is_dir():
        raise FileNotFoundError(f"Test repository not found: {REPOSITORY_PATH}")

    print("\n=== PHASE 6: CODE GENERATION AND PATCHING ===")

    plan = create_sample_plan()

    # Generate proposed patch.
    generator = CodeGenerationAgent()

    result = generator.generate_patch(
        plan=plan,
        repository_path=REPOSITORY_PATH,
    )

    print("\nGenerated:", result.summary)

    # Display proposed changes.
    for patch in result.patches:
        print(f"\nFile: {patch.file_path}")
        print(patch.diff)

    # Request explicit approval.
    approval = input("\nApply this patch? Type YES to continue: ")

    if approval.strip() != "YES":
        print("Patch application cancelled.")
        return

    # Apply approved patches.
    manager = PatchManager()

    for patch in result.patches:
        message = manager.apply_patch(
            repository_path=REPOSITORY_PATH,
            patch=patch,
        )
        print(message)

    print("\nPhase 6 workflow completed.")


if __name__ == "__main__":
    main()
