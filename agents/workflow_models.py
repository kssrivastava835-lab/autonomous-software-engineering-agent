from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from agents.issue_models import IssueInput, IssueAnalysis
from agents.planning_models import ImplementationPlan
from agents.code_generation_models import CodeGenerationResult
from rag.rag_pipeline import RAGResult
from workspace.integration_schemas import PatchIntegrationResult


class ExecutionRequest(BaseModel):
    """Validated input for the complete autonomous execution workflow."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        arbitrary_types_allowed=True,
    )

    issue: IssueInput
    repository_path: Path

    workspace_id: str | None = Field(default=None, min_length=1)
    patch_id: str | None = Field(default=None, min_length=1, max_length=64)

    test_command: list[StrictStr] = Field(
        default_factory=lambda: [
            "python",
            "-m",
            "pytest",
            "-q",
        ],
        min_length=1,
    )

    test_timeout_seconds: StrictInt = Field(
        default=300,
        ge=1,
        le=1800,
    )

    @field_validator("test_command")
    @classmethod
    def validate_test_command(
        cls,
        command: list[str],
    ) -> list[str]:
        if not command:
            raise ValueError("Test command cannot be empty.")

        if any(not argument.strip() for argument in command):
            raise ValueError("Test command arguments cannot be empty.")

        return command


class ExecutionResult(BaseModel):
    """Structured output from the complete autonomous execution workflow."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        arbitrary_types_allowed=True,
    )

    issue_analysis: IssueAnalysis
    retrieval: RAGResult
    implementation_plan: ImplementationPlan
    code_generation: CodeGenerationResult
    patch_integration: PatchIntegrationResult

    status: Literal[
        "passed",
        "failed",
        "timed_out",
        "error",
    ]

    @model_validator(mode="after")
    def validate_execution_status(self):
        """Ensure execution status matches the actual test execution status."""

        integration_status = self.patch_integration.test_result.status

        if self.status != integration_status:
            raise ValueError(
                "Execution status must match patch integration test status. "
                f"Execution status: {self.status}, "
                f"Test status: {integration_status}."
            )

        return self
