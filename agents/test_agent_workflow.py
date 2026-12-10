from pathlib import Path
from types import SimpleNamespace

import pytest

from agents.agent_workflow import AgentWorkflow


class FakeIssueAnalyzer:
    def __init__(self, calls):
        self.calls = calls

    def analyze(self, issue):
        self.calls.append(("analyze", issue))
        return SimpleNamespace(
            title="Fix division",
            problem="Division fails on zero",
            acceptance_criteria=["Return a clear error for zero"],
            affected_components=["calculator"],
        )


class FakeRAGPipeline:
    def __init__(self, calls, result):
        self.calls = calls
        self.result = result

    def run(self, query):
        self.calls.append(("retrieve", query))
        return self.result


class FakePlanningAgent:
    def __init__(self, calls, plan):
        self.calls = calls
        self.plan = plan

    def create_plan(self, analysis):
        self.calls.append(("plan", analysis))
        return self.plan


class FakeCodeGenerationAgent:
    def __init__(self, calls, proposal):
        self.calls = calls
        self.proposal = proposal

    def generate_patch(self, plan, repository_path):
        self.calls.append(("generate", plan, repository_path))
        return self.proposal


def make_workflow(calls):
    analysis_result = SimpleNamespace(
        title="Fix division",
        problem="Division fails on zero",
        acceptance_criteria=["Return a clear error for zero"],
        affected_components=["calculator"],
    )
    retrieval_result = SimpleNamespace(context=SimpleNamespace(text="Relevant code"))
    plan_result = object()
    proposal_result = object()

    workflow = AgentWorkflow(
        issue_analyzer=FakeIssueAnalyzer(calls),
        rag_pipeline=FakeRAGPipeline(calls, retrieval_result),
        planning_agent=FakePlanningAgent(calls, plan_result),
        code_generation_agent=FakeCodeGenerationAgent(calls, proposal_result),
    )
    return workflow, analysis_result, retrieval_result, plan_result, proposal_result


def test_run_orchestrates_steps_and_returns_proposal(tmp_path: Path):
    calls = []
    workflow, _, retrieval, plan, proposal = make_workflow(calls)
    issue = SimpleNamespace(title="Fix division")

    result = workflow.run(issue, tmp_path)

    assert [call[0] for call in calls] == [
        "analyze",
        "retrieve",
        "plan",
        "generate",
    ]
    assert calls[0][1] is issue
    assert "Fix division" in calls[1][1]
    assert calls[2][1] is result.issue_analysis
    assert calls[3][1] is plan
    assert calls[3][2] == str(tmp_path)

    assert result.retrieval is retrieval
    assert result.implementation_plan is plan
    assert result.code_generation is proposal


def test_run_rejects_nonexistent_repository(tmp_path: Path):
    calls = []
    workflow, *_ = make_workflow(calls)

    with pytest.raises(ValueError, match="not an existing directory"):
        workflow.run(SimpleNamespace(title="Issue"), tmp_path / "missing")

    assert calls == []
