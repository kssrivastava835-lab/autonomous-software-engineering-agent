from agents.issue_models import IssueAnalysis
from agents.planning_models import ImplementationPlan, PlanStep


class PlanningAgent:
    """Creates an implementation plan from an issue analysis."""

    def create_plan(self, issue: IssueAnalysis) -> ImplementationPlan:
        steps = []

        components = " ".join(issue.affected_components).lower()
        problem = issue.problem.lower()
        title = issue.title.lower()
        issue_text = f"{problem} {title}"

        # Step 1: Identify the likely source file.
        if "calculator" in components or any(
            word in issue_text for word in ["divide", "division", "calculator"]
        ):
            source_file = "app/calculator.py"

        elif "user" in components or "user" in issue_text:
            source_file = "app/user.py"

        else:
            source_file = "Identify the relevant source file"

        steps.append(
            PlanStep(
                step_number=1,
                file_path=source_file,
                action="modify",
                description=(f"Investigate and implement the fix for: {issue.problem}"),
            )
        )

        # Step 2: Plan test updates.
        if issue.test_requirements or issue.acceptance_criteria:
            steps.append(
                PlanStep(
                    step_number=2,
                    file_path="tests/",
                    action="modify",
                    description=(
                        "Add or update tests to verify the acceptance "
                        "criteria and expected behavior."
                    ),
                )
            )

        # Testing strategy.
        testing_strategy = issue.test_requirements + issue.acceptance_criteria

        if not testing_strategy:
            testing_strategy = [
                "Add tests for the reported problem.",
                "Run the relevant existing tests.",
                "Check that existing behavior remains correct.",
            ]

        # Identify risks.
        risks = []

        if issue.ambiguities:
            risks.append("Clarify ambiguous requirements before implementing the fix.")

        risks.append("Ensure the changes do not break existing functionality.")

        return ImplementationPlan(
            problem_summary=issue.problem,
            steps=steps,
            testing_strategy=testing_strategy,
            risks=risks,
        )


if __name__ == "__main__":
    sample_issue = IssueAnalysis(
        title="Division by zero causes a crash",
        problem="The divide function fails when the divisor is zero.",
        expected_behavior=["Handle division by zero safely."],
        acceptance_criteria=["Division by zero is handled correctly."],
        affected_components=["calculator"],
        test_requirements=[
            "Test division by zero.",
            "Test normal division.",
        ],
    )

    agent = PlanningAgent()
    plan = agent.create_plan(sample_issue)

    print(plan.model_dump_json(indent=2))
