# sandbox/test_docker_integration.py

"""Real Docker integration tests for the sandbox execution workflow."""

from pathlib import Path

import docker
import pytest
from docker.errors import DockerException

from sandbox.docker_runner import DockerRunner
from sandbox.result_parser import PytestResultParser
from sandbox.schemas import TestExecutionRequest as RequestSchema


IMAGE_NAME = "autonomous-agent-sandbox:1.0"


@pytest.fixture
def docker_client():
    """Connect to the real Docker Engine and verify the sandbox image."""

    client = docker.from_env(timeout=10)

    try:
        client.ping()
        client.images.get(IMAGE_NAME)
    except DockerException as exc:
        client.close()
        pytest.fail(f"Docker integration prerequisites failed: {exc}")

    yield client

    client.close()


@pytest.fixture
def runner(docker_client):
    """Create a runner using the real Docker client."""

    return DockerRunner(
        image_name=IMAGE_NAME,
        client=docker_client,
    )


def make_request(
    repository_path: Path,
    command=None,
    timeout_seconds=30,
):
    """Create a validated execution request."""

    return RequestSchema(
        repository_path=repository_path,
        command=command
        or [
            "python",
            "-m",
            "pytest",
            "-q",
        ],
        timeout_seconds=timeout_seconds,
    )


def test_real_container_executes_and_parses_passing_tests(
    runner,
    tmp_path,
):
    """Execute real pytest tests and parse their actual output."""

    test_file = tmp_path / "test_sample.py"

    test_file.write_text(
        """
def test_addition():
    assert 2 + 3 == 5


def test_string():
    assert "agent".upper() == "AGENT"
""",
        encoding="utf-8",
    )

    request = make_request(tmp_path)

    execution_result = runner.run(request)
    parsed_result = PytestResultParser.parse(execution_result)

    assert execution_result.status == "passed"
    assert execution_result.exit_code == 0

    assert parsed_result.tests_collected == 2
    assert parsed_result.tests_passed == 2
    assert parsed_result.tests_failed == 0
    assert parsed_result.tests_skipped == 0


def test_real_container_reports_failing_tests(
    runner,
    tmp_path,
):
    """Verify that an actual failing pytest command is reported."""

    test_file = tmp_path / "test_failure.py"

    test_file.write_text(
        """
def test_correct():
    assert 2 + 2 == 4


def test_incorrect():
    assert 2 + 2 == 5
""",
        encoding="utf-8",
    )

    request = make_request(tmp_path)

    execution_result = runner.run(request)
    parsed_result = PytestResultParser.parse(execution_result)

    assert execution_result.status == "failed"
    assert execution_result.exit_code == 1

    assert parsed_result.tests_collected == 2
    assert parsed_result.tests_passed == 1
    assert parsed_result.tests_failed == 1


def test_real_container_cannot_modify_read_only_repository(
    runner,
    tmp_path,
):
    """Verify that the repository mount is read-only."""

    request = make_request(
        tmp_path,
        command=[
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "Path('/workspace/forbidden.txt').write_text('blocked')"
            ),
        ],
    )

    execution_result = runner.run(request)

    assert execution_result.status == "failed"
    assert not (tmp_path / "forbidden.txt").exists()


def test_real_container_timeout(
    runner,
    tmp_path,
):
    """Verify that a long-running process is stopped by the timeout."""

    request = make_request(
        tmp_path,
        command=[
            "python",
            "-c",
            "import time; time.sleep(15)",
        ],
        timeout_seconds=2,
    )

    execution_result = runner.run(request)

    assert execution_result.status == "timed_out"
    assert execution_result.error_message is not None
    assert "2 seconds" in execution_result.error_message

