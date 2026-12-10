class WorkflowExecutionError(RuntimeError):
    """Raised when the autonomous execution workflow cannot complete."""

    def __init__(self, stage: str, message: str) -> None:
        self.stage = stage
        self.message = message

        super().__init__(f"Workflow failed during '{stage}': {message}")
