from typing import Literal

from pydantic import BaseModel, Field


# =========================================================
# PHASE 4: ISSUE ANALYSIS MODELS
# =========================================================


class IssueInput(BaseModel):
    """
    Represents the raw issue submitted by a developer.
    """

    title: str = Field(
        min_length=1,
        description="Short title of the issue.",
    )

    description: str = Field(
        default="",
        description="Full issue description.",
    )

    issue_number: int | None = Field(
        default=None,
        ge=1,
        description="Optional GitHub issue number.",
    )

    labels: list[str] = Field(
        default_factory=list,
        description="Labels attached to the issue.",
    )


class IssueAnalysis(BaseModel):
    """
    Structured understanding of a software engineering issue.
    """

    title: str

    issue_number: int | None = None

    problem: str = Field(
        description="Description of the problem to solve.",
    )

    expected_behavior: list[str] = Field(
        default_factory=list,
        description="Behaviors the software should exhibit.",
    )

    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Conditions that must be satisfied.",
    )

    affected_components: list[str] = Field(
        default_factory=list,
        description="Potentially affected code components.",
    )

    test_requirements: list[str] = Field(
        default_factory=list,
        description="Tests needed to verify the change.",
    )

    ambiguities: list[str] = Field(
        default_factory=list,
        description="Questions or unclear requirements.",
    )

    priority: Literal[
        "low",
        "medium",
        "high",
        "critical",
    ] = "medium"

    labels: list[str] = Field(
        default_factory=list,
    )
