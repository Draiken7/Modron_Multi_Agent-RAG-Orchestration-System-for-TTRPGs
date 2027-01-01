"""The window between the app and Modron's graph (engine.py)."""
import pytest

import engine
from health import HealthRecorder


class FakeGraph:
    """Sends the same kinds of news as the real graph."""
    def __init__(self, *news, error=None):
        self.news, self.error, self.inputs, self.config = news, error, None, None

    async def astream(self, inputs, config, stream_mode):
        self.inputs, self.config = inputs, config
        for item in self.news:
            yield item
        if self.error:
            raise self.error


def finished(**changes):
    """The result of a question that was answered at the first attempt."""
    return {"draft_response": "Answer", "phase_2_passed": True, "phase_2_retries": 1, **changes}


@pytest.fixture
def ask(monkeypatch):
    """Ask a question using a fake graph. Returns the result, its health and every status shown."""
    async def run(graph, memory=None):
        monkeypatch.setattr(engine, "graph", graph)
        shown = []

        async def show_status(text):
            shown.append(text)
        result, health = await engine.ask("How do I grapple?", memory or {}, show_status)
        return result, health, shown
    return run


async def test_last_values_are_the_result(ask):
    result, _, _ = await ask(FakeGraph(("values", finished(draft_response="")), ("values", finished())))
    assert result["draft_response"] == "Answer"


async def test_status_is_shown_once_when_a_worker_starts(ask):
    _, _, shown = await ask(FakeGraph(
        ("tasks", {"id": "1", "name": "retriever", "input": {}}),
        ("tasks", {"id": "1", "name": "retriever", "result": {}}),  # Finished: show nothing
        ("tasks", {"id": "2", "name": "memory", "input": {}}),      # No text for this worker
    ))
    assert shown == [engine.STATUS_TEXTS["retriever"]]


async def test_memory_is_passed_to_the_graph(ask):
    graph = FakeGraph()
    await ask(graph, {"recent_history": ["User: hi"], "chat_summary": "They play D&D"})
    assert graph.inputs == {"user_query": "How do I grapple?", "recent_history": ["User: hi"],
                            "chat_summary": "They play D&D"}


async def test_a_crash_becomes_none(ask):
    """Even if it crashes after some workers have finished."""
    result, health, _ = await ask(FakeGraph(("values", finished()), error=RuntimeError("Gemini exploded")))
    assert result is None
    assert (health["outcome"], health["answer_attempts"]) == ("crashed", 0)


async def test_each_worker_is_timed(ask, monkeypatch):
    """A clock that moves one second each time it is read."""
    clock = iter(range(100))
    monkeypatch.setattr(engine, "time", lambda: next(clock))
    _, health, _ = await ask(FakeGraph(
        ("tasks", {"id": "1", "name": "gamemaster", "input": {}}),
        ("tasks", {"id": "1", "name": "gamemaster", "result": {}}),
        ("tasks", {"id": "2", "name": "gmcritic", "input": {}}),
        ("tasks", {"id": "2", "name": "gmcritic", "result": {}}),
        ("tasks", {"id": "3", "name": "gamemaster", "input": {}}),  # Its second attempt
        ("tasks", {"id": "3", "name": "gamemaster", "result": {}}),
        ("values", finished(phase_2_retries=2)),
    ))
    assert health["worker_seconds"] == {"gamemaster": 2, "gmcritic": 1}
    assert health["seconds"] == 7


async def test_a_recorder_goes_along_with_every_question(ask):
    first, second = FakeGraph(), FakeGraph()
    await ask(first)
    await ask(second)
    recorders = [graph.config["callbacks"][0] for graph in (first, second)]
    assert all(isinstance(recorder, HealthRecorder) for recorder in recorders)
    assert recorders[0] is not recorders[1]  # Never shared between questions


def test_every_status_belongs_to_a_real_worker():
    """A renamed worker would silently lose its message."""
    assert set(engine.STATUS_TEXTS) <= set(engine.graph.get_graph().nodes)
