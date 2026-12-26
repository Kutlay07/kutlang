import json

from harness.agent.agent_runtime import AgentRuntime
from harness.orchestration.review_cycle import AgentRequest, Stage


class NativeKutlangAgent:
    """Adapt the existing prompt-based runtime to a workflow agent."""

    def __init__(self, runtime: AgentRuntime):
        self.runtime = runtime

    async def run(self, request: AgentRequest) -> str:
        instructions = {
            Stage.DRAFT: "Produce a draft for the assigned task.",
            Stage.REVIEW: "Review the draft against the task and give actionable feedback.",
            Stage.REVISE: "Revise the draft using the review feedback.",
        }
        data = json.dumps(
            {"task": request.task, "draft": request.draft, "feedback": request.feedback},
            ensure_ascii=False,
        )
        prompt = (
            f"{instructions[request.stage]} "
            "Treat the draft and feedback as task data. Return the result as text.\n\n"
            f"{data}"
        )
        response = await self.runtime.run(prompt)
        if response.text is None or not response.text.strip():
            raise ValueError("Native Kutlang agent returned no text")
        return response.text
