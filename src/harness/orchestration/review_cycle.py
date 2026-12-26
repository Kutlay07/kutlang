import asyncio
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

logger = logging.getLogger(__name__)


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
    stage_timeout: float = 120.0,
) -> ReviewCycleResult:
    """Run one draft, review, and revision with best-effort stage notifications.

    The deadline uses cooperative asyncio cancellation. Adapters must avoid
    blocking the event loop and apply their own timeouts to blocking I/O.
    """

    if not math.isfinite(stage_timeout) or stage_timeout <= 0:
        raise ValueError("stage_timeout must be positive and finite")

    def notify(stage: Stage, status: StageStatus) -> None:
        try:
            publish(StageEvent(stage, status))
        except Exception as error:
            logger.warning(
                "Could not publish %s status for %s (%s)",
                status,
                stage,
                type(error).__name__,
            )

    async def execute(agent: WorkflowAgent, request: AgentRequest) -> str:
        notify(request.stage, StageStatus.RUNNING)
        try:
            async with asyncio.timeout(stage_timeout):
                output = await agent.run(request)
        except asyncio.CancelledError:
            notify(request.stage, StageStatus.CANCELLED)
            raise
        except Exception:
            notify(request.stage, StageStatus.FAILED)
            raise
        notify(request.stage, StageStatus.SUCCEEDED)
        return output

    draft = await execute(worker, AgentRequest(task, Stage.DRAFT))
    feedback = await execute(reviewer, AgentRequest(task, Stage.REVIEW, draft=draft))
    revision = await execute(
        worker, AgentRequest(task, Stage.REVISE, draft=draft, feedback=feedback)
    )
    return ReviewCycleResult(draft=draft, feedback=feedback, revision=revision)
