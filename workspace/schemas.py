# workspace/schemas.py

"""Pydantic schemas for isolated repository workspace management."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceRequest(BaseModel):
    """Input data required to create an isolated workspace."""

    model_config = ConfigDict(extra="forbid")

    repository_path: Path = Field(
        ...,
        description="Path to the original source repository.",
    )

    workspace_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
        description="Optional caller-provided workspace identifier.",
    )


class WorkspaceResult(BaseModel):
    """Structured information about a successfully created workspace."""

    model_config = ConfigDict(extra="forbid")

    workspace_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
    )

    source_repository_path: Path = Field(
        ...,
        description="Resolved path of the original repository.",
    )

    workspace_path: Path = Field(
        ...,
        description="Path of the isolated working directory.",
    )

    status: Literal["created"] = "created"
