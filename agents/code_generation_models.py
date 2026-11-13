from typing import Literal

from pydantic import BaseModel, Field


class FilePatch(BaseModel):
    """Represents a proposed change to one repository file."""

    file_path: str = Field(min_length=1)

    action: Literal["create", "modify", "delete"]

    original_content: str | None = None

    updated_content: str | None = None

    diff: str = Field(
        default="",
        description="Unified diff showing the proposed changes.",
    )


class CodeGenerationResult(BaseModel):
    """Represents the complete code generation result."""

    summary: str = Field(min_length=1)

    patches: list[FilePatch] = Field(min_length=1)

    warnings: list[str] = Field(default_factory=list)


if __name__ == "__main__":

    result = CodeGenerationResult(
        summary="Fixed division by zero handling.",
        patches=[
            FilePatch(
                file_path="app/calculator.py",
                action="modify",
                original_content=(
                    "def divide(a, b):\n"
                    "    return a / b"
                ),
                updated_content=(
                    "def divide(a, b):\n"
                    "    if b == 0:\n"
                    "        raise ValueError('Cannot divide by zero')\n"
                    "    return a / b"
                ),
                diff="Example proposed change",
            )
        ],
        warnings=[],
    )

    print(result.model_dump_json(indent=2))