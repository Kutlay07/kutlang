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


@pytest.mark.asyncio
async def test_review_deadline_cancels_waiting_agent_and_skips_revision():
    class WaitingReviewer:
        async def run(self, request: AgentRequest) -> str:
            await asyncio.Event().wait()
            pytest.fail("Expected the review to be cancelled")

    worker = FakeAgent(["Draft"])
    events = []

    with pytest.raises(TimeoutError):
        await run_review_cycle(
            "Improve docs",
            worker,
            WaitingReviewer(),
            publish=events.append,
            stage_timeout=0.01,
        )

    assert [request.stage for request in worker.requests] == [Stage.DRAFT]
    assert events[-1] == StageEvent(Stage.REVIEW, StageStatus.FAILED)


@pytest.mark.asyncio
async def test_publisher_failure_preserves_agent_outcomes(caplog):
    def broken_publisher(event: StageEvent) -> None:
        if event.status is not StageStatus.RUNNING:
            raise OSError("Event sink unavailable")

    completed = await run_review_cycle(
        "Improve docs",
        FakeAgent(["Draft", "Revision"]),
        FakeAgent(["Feedback"]),
        publish=broken_publisher,
    )
    assert completed.revision == "Revision"

    for error in (RuntimeError("review failed"), asyncio.CancelledError()):
        with pytest.raises(type(error)) as raised:
            await run_review_cycle(
                "Improve docs", FakeAgent(["Draft"]), FakeAgent([error]),
                publish=broken_publisher,
            )
        assert raised.value is error

    assert "Could not publish failed status for review" in caplog.text
