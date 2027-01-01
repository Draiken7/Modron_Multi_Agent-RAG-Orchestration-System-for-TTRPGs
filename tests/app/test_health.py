"""What is measured about each question (health.py)."""
import asyncio
import logging

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph

from health import HealthRecorder, build_health, get_outcome
from src.graph.graph_models import ModelManager
from src.graph.graph_nodes import GameMasterNode
from src.graph.graph_registry import PromptRegistry
from src.graph.graph_state import GameMasterState

USAGE = {"input_tokens": 90, "output_tokens": 10, "total_tokens": 100}


@pytest.fixture
def google(monkeypatch):
    """Replace Google's answers. Put a model's name in "down" to make it fail."""
    down = set()

    def reply(self, *args, **kwargs):
        if any(name in self.model for name in down):
            raise TimeoutError("Google is too slow")
        message = AIMessage("ANSWER", usage_metadata=USAGE)
        return ChatResult(generations=[ChatGeneration(message=message)])
    monkeypatch.setattr(ChatGoogleGenerativeAI, "_generate", reply)
    return down


async def ask_game_master(recorder):
    """One question through a graph with only the Game Master, with the real models setup."""
    workflow = StateGraph(GameMasterState)
    workflow.add_node("gamemaster", GameMasterNode(chain=PromptRegistry().gm_prompt | ModelManager().gm))
    workflow.set_entry_point("gamemaster")
    workflow.add_edge("gamemaster", END)
    return await workflow.compile().ainvoke({"user_query": "How do I grapple?"}, {"callbacks": [recorder]})


def counts(recorder):
    return recorder.ai_calls, recorder.failed_calls, recorder.tokens


async def test_a_normal_call(google):
    recorder = HealthRecorder()
    await ask_game_master(recorder)
    assert counts(recorder) == (1, 0, 100)


async def test_a_failed_call_and_its_backup(google, caplog):
    google.add("gemini-3.5-flash-lite")  # The Game Master's main model
    recorder = HealthRecorder()
    with caplog.at_level(logging.WARNING, logger="health"):
        await ask_game_master(recorder)
    assert counts(recorder) == (2, 1, 100)
    assert "'gamemaster' failed: TimeoutError" in caplog.text


async def test_both_models_down(google):
    google.add("gemini")
    recorder = HealthRecorder()
    await ask_game_master(recorder)
    assert counts(recorder) == (2, 2, 0)


async def test_two_questions_at_once_are_counted_apart(google):
    first, second = HealthRecorder(), HealthRecorder()
    await asyncio.gather(ask_game_master(first), ask_game_master(second))
    assert counts(first) == counts(second) == (1, 0, 100)


async def test_a_reply_without_a_token_count_is_harmless(google, monkeypatch):
    monkeypatch.setitem(USAGE, "total_tokens", 0)
    recorder = HealthRecorder()
    recorder.on_llm_end(None)
    await ask_game_master(recorder)
    assert counts(recorder) == (1, 0, 0)


@pytest.mark.parametrize("result, outcome", [
    (None, "crashed"),
    ({}, "game_unclear"),  # The graph leaves out values that no worker set
    ({"phase_2_passed": True, "phase_2_retries": 3}, "answered"),
    ({"phase_2_passed": False, "phase_2_retries": 4}, "gave_up"),
])
def test_outcome(result, outcome):
    assert get_outcome(result) == outcome


def test_the_health_chart_holds_numbers_but_no_private_text():
    recorder = HealthRecorder()
    recorder.ai_calls, recorder.failed_calls, recorder.tokens = 5, 1, 5200
    result = {"user_query": "SECRET", "draft_response": "SECRET", "phase_2_passed": True, "phase_2_retries": 1}
    health = build_health(result, 9.4321, {"gamemaster": 4.0004}, recorder)

    assert health.pop("asked_at").tzinfo is not None
    assert health == {
        "outcome": "answered", "seconds": 9.43, "worker_seconds": {"gamemaster": 4.0},
        "answer_attempts": 1, "ai_calls": 5, "failed_calls": 1, "tokens": 5200,
    }


def test_a_broken_chart_never_costs_the_user_their_answer():
    assert build_health({"phase_2_retries": 1}, "not a number", {}, HealthRecorder()) is None
