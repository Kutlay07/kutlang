import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Stage(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    REVISE = "revise"


class StageStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class AgentRequest:
    task: str
    stage: Stage
    draft: str | None = None
    feedback: str | None = None


class WorkflowAgent(Protocol):
    async def run(self, request: AgentRequest) -> str: ...


@dataclass(frozen=True)
class StageEvent:
    stage: Stage
    status: StageStatus


@dataclass(frozen=True)
class ReviewCycleResult:
    draft: str
    feedback: str
    revision: str


async def run_review_cycle(
    task: str,
    worker: WorkflowAgent,
    reviewer: WorkflowAgent,
    *,
    publish: Callable[[StageEvent], None],
) -> ReviewCycleResult:
    """Run one draft, review, and revision; publish stage transitions in order."""

    async def execute(agent: WorkflowAgent, request: AgentRequest) -> str:
        publish(StageEvent(request.stage, StageStatus.RUNNING))
        try:
            output = await agent.run(request)
        except asyncio.CancelledError:
            publish(StageEvent(request.stage, StageStatus.CANCELLED))
            raise
        except Exception:
            publish(StageEvent(request.stage, StageStatus.FAILED))
            raise
        publish(StageEvent(request.stage, StageStatus.SUCCEEDED))
        return output

    draft = await execute(worker, AgentRequest(task, Stage.DRAFT))
    feedback = await execute(reviewer, AgentRequest(task, Stage.REVIEW, draft=draft))
    revision = await execute(
        worker, AgentRequest(task, Stage.REVISE, draft=draft, feedback=feedback)
    )
    return ReviewCycleResult(draft=draft, feedback=feedback, revision=revision)
