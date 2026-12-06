# sandbox/sandbox_manager.py

"""Coordinate sandbox execution and pytest result processing."""

from __future__ import annotations

import logging

from sandbox.docker_runner import DockerRunner
from sandbox.result_parser import PytestResultParser
from sandbox.schemas import (
    TestExecutionRequest,
    TestExecutionResult,
)


logger = logging.getLogger(__name__)


class SandboxManager:
    """
    Coordinate Docker-based test execution and result parsing.

    Responsibilities:
    1. Receive a validated execution request.
    2. Delegate execution to DockerRunner.
    3. Parse the execution output.
    4. Return a structured execution result.

    Docker lifecycle management remains the responsibility
    of DockerRunner.
    """

    def __init__(
        self,
        docker_runner: DockerRunner | None = None,
    ) -> None:
        """
        Initialize the SandboxManager.

        Dependency injection allows tests to supply a mocked
        DockerRunner without requiring a real Docker daemon.
        """

        self.docker_runner = (
            docker_runner if docker_runner is not None else DockerRunner()
        )

    def execute(
        self,
        request: TestExecutionRequest,
    ) -> TestExecutionResult:
        """
        Execute repository tests and return parsed results.

        Existing domain exceptions are allowed to propagate
        to the calling application.
        """

        logger.info(
            "Sandbox execution requested for repository: %s",
            request.repository_path,
        )

        try:
            # Step 1: Execute tests inside Docker.
            execution_result = self.docker_runner.run(request)

            # Step 2: Parse pytest output.
            parsed_result = PytestResultParser.parse(execution_result)

            # Step 3: Log the final execution status.
            logger.info(
                "Sandbox execution completed. "
                "Status: %s | Exit code: %s | Duration: %.2f seconds",
                parsed_result.status,
                parsed_result.exit_code,
                parsed_result.duration_seconds,
            )

            # Step 4: Return structured execution results.
            return parsed_result

        except Exception:
            logger.exception(
                "Sandbox orchestration failed for repository: %s",
                request.repository_path,
            )
            raise

