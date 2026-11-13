from typing import Literal

from pydantic import BaseModel, Field


class PlanStep(BaseModel):
    """Represents one step in an implementation plan."""

    step_number: int = Field(ge=1)

    file_path: str = Field(
        min_length=1,
        description="Path of the file involved in this step.",
    )

    action: Literal["create", "modify", "delete"]

    description: str = Field(
        min_length=1,
        description="What needs to be done in this step.",
    )


class ImplementationPlan(BaseModel):
    """Represents the complete implementation plan."""

    problem_summary: str = Field(min_length=1)


    steps: list[PlanStep] = Field(min_length=1)

    testing_strategy: list[str] = Field(default_factory=list)

    risks: list[str] = Field(default_factory=list)
