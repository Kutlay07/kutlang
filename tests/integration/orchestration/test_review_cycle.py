import asyncio
from dataclasses import dataclass, field

import pytest

from harness.orchestration.review_cycle import (
    AgentRequest,
    Stage,
    StageEvent,
    StageStatus,
    run_review_cycle,
)


@dataclass
class FakeAgent:
    responses: list[str | BaseException]
    requests: list[AgentRequest] = field(default_factory=list)

    async def run(self, request: AgentRequest) -> str:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


@pytest.mark.asyncio
async def test_worker_revises_its_draft_using_reviewer_feedback():
    worker = FakeAgent(["Run the app.", "Run the app with python -m harness."])
    reviewer = FakeAgent(["Include the launch command."])
    events = []

    result = await run_review_cycle(
        "Improve the setup instructions", worker, reviewer, publish=events.append
    )

    assert reviewer.requests == [
        AgentRequest("Improve the setup instructions", Stage.REVIEW, draft=result.draft)
    ]
    assert worker.requests == [
        AgentRequest("Improve the setup instructions", Stage.DRAFT),
        AgentRequest(
            "Improve the setup instructions",
            Stage.REVISE,
            draft="Run the app.",
            feedback="Include the launch command.",
        ),
    ]
    assert result.draft == "Run the app."
    assert result.feedback == "Include the launch command."
    assert result.revision == "Run the app with python -m harness."
    assert events == [
        StageEvent(stage, status)
        for stage in (Stage.DRAFT, Stage.REVIEW, Stage.REVISE)
        for status in (StageStatus.RUNNING, StageStatus.SUCCEEDED)
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "status"),
    [
        (RuntimeError("review failed"), StageStatus.FAILED),
        (asyncio.CancelledError(), StageStatus.CANCELLED),
    ],
)
async def test_review_failure_or_cancellation_stops_the_cycle(error, status):
    worker = FakeAgent(["Draft"])
    reviewer = FakeAgent([error])
    events = []

    with pytest.raises(type(error)) as raised:
        await run_review_cycle("Improve docs", worker, reviewer, publish=events.append)

    assert raised.value is error
    assert [request.stage for request in worker.requests] == [Stage.DRAFT]
    assert events == [
        StageEvent(Stage.DRAFT, StageStatus.RUNNING),
        StageEvent(Stage.DRAFT, StageStatus.SUCCEEDED),
        StageEvent(Stage.REVIEW, StageStatus.RUNNING),
        StageEvent(Stage.REVIEW, status),
    ]
