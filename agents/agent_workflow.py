from dataclasses import dataclass
from pathlib import Path

from agents.code_generation_agent import CodeGenerationAgent
from agents.code_generation_models import CodeGenerationResult
from agents.issue_analyzer import IssueAnalyzer
from agents.issue_models import IssueAnalysis, IssueInput
from agents.planning_agent import PlanningAgent
from agents.planning_models import ImplementationPlan
from rag.rag_pipeline import RAGPipeline, RAGResult


@dataclass(frozen=True)
class AgentWorkflowResult:
    """A proposal bundle; this workflow does not modify the repository."""

    issue_analysis: IssueAnalysis
    retrieval: RAGResult
    implementation_plan: ImplementationPlan
    code_generation: CodeGenerationResult


class AgentWorkflow:
    """Orchestrate issue analysis, retrieval, planning, and patch proposal."""

    def __init__(
        self,
        issue_analyzer: IssueAnalyzer,
        rag_pipeline: RAGPipeline,
        planning_agent: PlanningAgent,
        code_generation_agent: CodeGenerationAgent,
    ) -> None:
        self.issue_analyzer = issue_analyzer
        self.rag_pipeline = rag_pipeline
        self.planning_agent = planning_agent
        self.code_generation_agent = code_generation_agent

    def run(
        self,
        issue: IssueInput,
        repository_path: str | Path,
    ) -> AgentWorkflowResult:
        """Build a proposal from an issue without applying its patch."""
        repository = Path(repository_path)

        if not repository.is_dir():
            raise ValueError(
                f"Repository path is not an existing directory: {repository}"
            )

        analysis = self.issue_analyzer.analyze(issue)

        retrieval_query = "\n".join(
            part
            for part in (
                analysis.title,
                analysis.problem,
                "Acceptance criteria: " + "; ".join(analysis.acceptance_criteria),
                "Affected components: " + "; ".join(analysis.affected_components),
            )
            if part.strip()
        )

        retrieval = self.rag_pipeline.run(retrieval_query)
        plan = self.planning_agent.create_plan(analysis)
        proposal = self.code_generation_agent.generate_patch(
            plan,
            str(repository),
        )

        return AgentWorkflowResult(
            issue_analysis=analysis,
            retrieval=retrieval,
            implementation_plan=plan,
            code_generation=proposal,
        )
