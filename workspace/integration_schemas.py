"""Typed contracts for workspace, patch, and test execution integration."""

from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
)

from sandbox.schemas import TestExecutionResult


class PatchIntegrationRequest(BaseModel):
    """Request to create a workspace, apply a patch, and execute tests."""

    model_config = ConfigDict(extra="forbid")

    repository_path: Path
    patch_content: str = Field(min_length=1)

    workspace_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
    )

    patch_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
    )

    test_command: list[StrictStr] = Field(
        default_factory=lambda: ["python", "-m", "pytest", "-q"],
        min_length=1,
    )

    test_timeout_seconds: StrictInt = Field(
        default=300,
        ge=1,
        le=1800,
    )

    @field_validator("patch_content")
    @classmethod
    def validate_patch_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Patch content cannot be empty.")

        if "\x00" in value:
            raise ValueError("Patch content cannot contain null bytes.")

        return value

    @field_validator("test_command")
    @classmethod
    def validate_test_command(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("Test command cannot be empty.")

        if any(not argument.strip() for argument in value):
            raise ValueError("Test command arguments cannot be empty.")

        return value


class PatchIntegrationResult(BaseModel):
    """Result of workspace creation, patch application, and test execution."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    workspace_path: Path
    patch_id: str
    affected_files: list[str]

    test_result: TestExecutionResult

    status: Literal["completed"] = "completed"
    message: str
