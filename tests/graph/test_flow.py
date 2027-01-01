"""Whole questions through the real graph, with a fake AI and a fake search (graph_builder.py, graph_edges.py)."""
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda

import engine
from src import schema
from src.graph.graph_builder import build_graph
from src.graph.graph_registry import PromptRegistry


class FakeAI:
    """
    Plays every AI worker. You choose the game the router picks, and whether each critic is happy.
    """
    def __init__(self, game="dungeons_and_dragons", router_ok=True, answer_ok=True):
        self.keys = []  # The API key that came with each AI call

        def remember_key(config):
            self.keys.append(config.get("configurable", {}).get("fast_api_key"))

        def fixed_form(form):
            replies = {
                schema.QueryIntent: SimpleNamespace(system=[schema.SystemChoices[game]], clean_query="grapple"),
                schema.RouterGraderOutput: SimpleNamespace(passed=router_ok, feedback="no"),
                schema.GMGraderOutput: SimpleNamespace(passed=answer_ok, feedback="no"),
                schema.SystemCAOutput: SimpleNamespace(system=[schema.SystemChoices[game]]),
                schema.KeyExpansionOutput: SimpleNamespace(keywords=["restrained"]),
                schema.HyDEOutput: SimpleNamespace(keywords=["speed"], system=[game]),
            }

            def reply(prompt, config):
                remember_key(config)
                return replies[form]
            return RunnableLambda(reply)

        def text(prompt, config):
            remember_key(config)
            words = prompt.to_string()
            if "memory manager" in words:
                return AIMessage("SUMMARY")
            return AIMessage("ANSWER" if "Game Master.\nYour job" in words else "WHICH GAME?")

        model = RunnableLambda(text)
        object.__setattr__(model, "with_structured_output", fixed_form)
        self.model = model

    def __getattr__(self, worker):
        return self.model


class FakeSearch:
    def retrieve(self, **options):
        return ["rule"]

    def get_unfiltered_top_k(self, *args):
        return ["rule"]

    def format_docs_with_metadata(self, docs):
        return "rules"


def run(ai, **inputs):
    """Ask one question. Returns the workers that ran, in order, and the final result."""
    path, result = [], None
    question = {"user_query": "How do I grapple?", **inputs}
    for kind, data in build_graph(ai, FakeSearch()).stream(question, stream_mode=["tasks", "values"]):
        if kind == "values":
            result = data
        elif "input" in data:
            path.append(data["name"])
    return path, result


ANSWER = ["gamemaster", "gmcritic"]


def test_normal_question():
    path, result = run(FakeAI())
    assert path == ["router", "routercritic", "retriever", *ANSWER, "memory"]
    assert result["draft_response"] == "ANSWER"
    assert result["recent_history"] == ["User: How do I grapple?", "AI: ANSWER"]
    assert result["retrieved_docs"] == ["rule"]  # The app needs these to show sources


def test_unknown_game_asks_which_one():
    path, result = run(FakeAI(game="multiple"))
    assert path == ["router", "routercritic", "retriever", "summarizer", "memory"]
    assert result["draft_response"] == "WHICH GAME?"


def test_router_gets_two_attempts_and_its_game_is_kept():
    path, result = run(FakeAI(game="blades_in_the_dark", router_ok=False))
    assert path == ["router", "routercritic"] * 2 + ["routerfail", "retriever", *ANSWER, "memory"]
    assert result["guessed_systems"] == ["blades_in_the_dark"]


def test_rejected_answers_use_every_second_chance_then_stop():
    path, result = run(FakeAI(answer_ok=False))
    assert path == ["router", "routercritic", "retriever", *ANSWER, *ANSWER,
                    "systemca", "keyexpansion", "retriever", *ANSWER,
                    "hyde", "retriever", *ANSWER, "gmfailsafe", "memory"]
    assert "apologize" in result["draft_response"]


def test_long_chat_is_summarized():
    history = [f"line {number}" for number in range(10)]
    _, result = run(FakeAI(), recent_history=history)
    assert result["chat_summary"] == "SUMMARY"
    assert len(result["recent_history"]) == 10


def test_questions_do_not_leak_into_each_other():
    """Every user shares one graph, so it must remember nothing by itself."""
    graph = build_graph(FakeAI(), FakeSearch())
    graph.invoke({"user_query": "First user"})
    second = graph.invoke({"user_query": "Second user"})
    assert second["recent_history"] == ["User: Second user", "AI: ANSWER"]


@pytest.mark.parametrize("ai, ai_calls", [
    (FakeAI(answer_ok=False), 14),    # Uses every AI worker except the summarizer
    (FakeAI(game="multiple"), 4),     # Uses the summarizer
])
async def test_every_ai_call_gets_the_config_of_its_question(ai, ai_calls):
    """A user's own API key and the health recorder travel in the config. The app runs the graph with await."""
    history = [f"line {number}" for number in range(10)]
    question = {"user_query": "How do I grapple?", "recent_history": history}
    await build_graph(ai, FakeSearch()).ainvoke(question, {"configurable": {"fast_api_key": "user-key"}})
    assert ai.keys == ["user-key"] * ai_calls


def test_broken_model_setup_stops_the_app():
    with pytest.raises(Exception):
        build_graph(None, FakeSearch())


@pytest.mark.parametrize("name, needs", [
    ("router_prompt", {"question", "chat_summary", "recent_history", "feedback", "active_systems"}),
    ("grader_prompt", {"question", "chat_summary", "recent_history", "active_systems", "selected_systems", "clean_query"}),
    ("summarizer_prompt", {"question", "chat_summary", "recent_history", "retrieved_context", "active_systems"}),
    ("gm_prompt", {"question", "chat_summary", "recent_history", "retrieved_context"}),
    ("gmcritic_prompt", {"retrieved_context", "draft_response"}),
    ("memory_prompt", {"chat_summary", "new_lines"}),
])
def test_prompts_ask_for_the_right_blanks(name, needs):
    """A stray { } in a prompt would crash every question."""
    prompt: ChatPromptTemplate = getattr(PromptRegistry(), name)
    assert set(prompt.input_variables) == needs


@pytest.mark.parametrize("ai, outcome, attempts", [
    (FakeAI(), "answered", 1),
    (FakeAI(answer_ok=False), "gave_up", 4),
    (FakeAI(game="multiple"), "game_unclear", 0),
])
async def test_health_of_every_kind_of_question(ai, outcome, attempts, monkeypatch):
    """The real graph and the app's ask() together."""
    async def show_status(text):
        pass
    monkeypatch.setattr(engine, "graph", build_graph(ai, FakeSearch()))
    result, health = await engine.ask("How do I grapple?", {"recent_history": [], "chat_summary": ""}, show_status)
    assert result["draft_response"]
    assert (health["outcome"], health["answer_attempts"]) == (outcome, attempts)
    assert "memory" in health["worker_seconds"]
