# sandbox/docker_runner.py

"""Secure Docker-based execution of repository tests."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import docker
from docker.errors import (
    DockerException,
    ImageNotFound,
)
# sandbox/docker_runner.py

from requests.exceptions import (
    ConnectionError as RequestsConnectionError,
    Timeout as RequestTimeout,
)

from sandbox.exceptions import (
    ContainerCleanupError,
    ContainerStartError,
    DockerUnavailableError,
    ImageBuildError,
    RepositoryValidationError,
)
from sandbox.schemas import TestExecutionRequest, TestExecutionResult

logger = logging.getLogger(__name__)


class DockerRunner:
    """Execute repository test commands inside a restricted Docker container."""

    def __init__(
        self,
        image_name: str = "autonomous-agent-sandbox:1.0",
        client: Any | None = None,
    ) -> None:
        self.image_name = image_name
        self.client = client if client is not None else docker.from_env(timeout=10)

    @staticmethod
    def _validate_repository(repository_path: Path) -> Path:
        """Resolve and validate the repository directory."""

        try:
            resolved_path = repository_path.expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise RepositoryValidationError(
                f"Repository path does not exist or cannot be resolved: {exc}"
            ) from exc

        if not resolved_path.is_dir():
            raise RepositoryValidationError(
                "Repository path must point to a directory."
            )

        return resolved_path

    def _check_docker(self) -> None:
        """Verify Docker daemon availability and image existence."""

        try:
            self.client.ping()
        except DockerException as exc:
            raise DockerUnavailableError(
                f"Unable to connect to Docker daemon: {exc}"
            ) from exc

        try:
            self.client.images.get(self.image_name)
        except ImageNotFound as exc:
            raise ImageBuildError(
                f"Sandbox image '{self.image_name}' was not found. "
                "Build the image before running tests."
            ) from exc
        except DockerException as exc:
            raise DockerUnavailableError(
                f"Unable to inspect sandbox image: {exc}"
            ) from exc

    @staticmethod
    def _decode_output(output: bytes | str | None) -> str:
        if output is None:
            return ""

        if isinstance(output, bytes):
            return output.decode("utf-8", errors="replace")

        return str(output)

    # sandbox/docker_runner.py

    @staticmethod
    def _is_read_timeout(exc: BaseException) -> bool:
        """Detect read timeouts wrapped by the Requests library."""

        pending = [exc]
        visited = set()

        while pending:
            current = pending.pop()

            if id(current) in visited:
                continue

            visited.add(id(current))

            if isinstance(current, RequestTimeout):
                return True

            if "read timed out" in str(current).lower():
                return True

            if current.__cause__ is not None:
                pending.append(current.__cause__)

            if current.__context__ is not None:
                pending.append(current.__context__)

            pending.extend(
                arg for arg in current.args if isinstance(arg, BaseException)
            )

        return False

    def run(self, request: TestExecutionRequest) -> TestExecutionResult:
        """Execute the requested command and always attempt container cleanup."""

        started_at = time.perf_counter()
        container = None

        stdout = ""
        stderr = ""
        exit_code = None
        status = "error"
        error_message = None

        repository_path = self._validate_repository(request.repository_path)
        self._check_docker()

        try:
            logger.info(
                "Starting sandbox execution for repository: %s",
                repository_path,
            )

            container = self.client.containers.run(
                image=self.image_name,
                command=request.command,
                detach=True,
                working_dir="/workspace",
                user="10001:10001",
                network_disabled=True,
                mem_limit="512m",
                nano_cpus=1_000_000_000,
                pids_limit=128,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                read_only=True,
                tmpfs={
                    "/tmp": "rw,noexec,nosuid,size=64m",
                },
                volumes={
                    str(repository_path): {
                        "bind": "/workspace",
                        "mode": "ro",
                    }
                },
                auto_remove=False,
            )

        except DockerException as exc:
            raise ContainerStartError(
                f"Unable to start sandbox container: {exc}"
            ) from exc

        try:
            try:
                result = container.wait(timeout=request.timeout_seconds)
                exit_code = result.get("StatusCode")

                stdout = self._decode_output(container.logs(stdout=True, stderr=False))
                stderr = self._decode_output(container.logs(stdout=False, stderr=True))

                status = "passed" if exit_code == 0 else "failed"

            # sandbox/docker_runner.py

            except (
                RequestTimeout,
                RequestsConnectionError,
            ) as exc:
                if self._is_read_timeout(exc):
                    status = "timed_out"
                    error_message = (
                        f"Test execution exceeded {request.timeout_seconds} seconds."
                    )

                    logger.warning(
                        "Sandbox execution timed out after %s seconds.",
                        request.timeout_seconds,
                    )

                    try:
                        container.kill()
                    except DockerException:
                        logger.exception("Failed to kill timed-out container.")

                    stdout = self._decode_output(
                        container.logs(stdout=True, stderr=False)
                    )
                    stderr = self._decode_output(
                        container.logs(stdout=False, stderr=True)
                    )

                else:
                    status = "error"
                    error_message = f"Docker connection error during execution: {exc}"

                    logger.exception("Docker connection failed during execution.")

            except DockerException as exc:
                status = "error"
                error_message = f"Docker execution error: {exc}"
                logger.exception("Docker execution failed.")

        finally:
            try:
                container.remove(force=True)
                logger.info("Sandbox container cleaned up.")
            except DockerException as exc:
                logger.exception("Sandbox container cleanup failed.")
                raise ContainerCleanupError(
                    f"Unable to remove sandbox container: {exc}"
                ) from exc

        duration = time.perf_counter() - started_at

        logger.info(
            "Sandbox execution finished with status '%s' in %.2f seconds.",
            status,
            duration,
        )

        return TestExecutionResult(
            status=status,
            exit_code=exit_code,
            duration_seconds=duration,
            stdout=stdout,
            stderr=stderr,
            error_message=error_message,
        )
