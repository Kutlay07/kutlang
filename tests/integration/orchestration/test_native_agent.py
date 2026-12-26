import json
from unittest.mock import MagicMock

import pytest

from harness.agent.agent_response import AgentResponse
from harness.agent.agent_runtime import AgentRuntime
from harness.llm.base_llm import BaseLLM
from harness.orchestration.native_agent import NativeKutlangAgent
from harness.orchestration.review_cycle import AgentRequest, Stage, run_review_cycle
from harness.tools.tool_registry import ToolRegistry


@pytest.fixture
def native_runtime():
    llm = MagicMock(spec=BaseLLM)
    runtime = AgentRuntime(
        llm=llm,
        tools=ToolRegistry([]),
        policy_engine=MagicMock(),
        approval_broker=MagicMock(),
        audit_emitter=MagicMock(),
        context_assembler=MagicMock(),
        conversation_section_producer=MagicMock(),
    )
    return runtime, llm


@pytest.mark.asyncio
async def test_native_runtime_can_work_and_review_in_the_same_cycle(native_runtime):
    runtime, llm = native_runtime
    llm.generate.side_effect = [
        AgentResponse(text="Draft"),
        AgentResponse(text="Feedback"),
        AgentResponse(text="Revision"),
    ]
    agent = NativeKutlangAgent(runtime)

    result = await run_review_cycle("Improve docs", agent, agent, publish=lambda event: None)

    prompts = [call.args[0][0].content for call in llm.generate.call_args_list]
    assert len(prompts) == 3
    review = json.loads(prompts[1].split("\n\n", 1)[1])
    revision = json.loads(prompts[2].split("\n\n", 1)[1])
    assert review["draft"] == "Draft"
    assert revision == {"task": "Improve docs", "draft": "Draft", "feedback": "Feedback"}
    assert result.revision == "Revision"


@pytest.mark.asyncio
async def test_native_runtime_without_text_fails_stage(native_runtime):
    runtime, llm = native_runtime
    llm.generate.return_value = AgentResponse()

    with pytest.raises(ValueError, match="returned no text"):
        await NativeKutlangAgent(runtime).run(AgentRequest("Improve docs", Stage.DRAFT))
