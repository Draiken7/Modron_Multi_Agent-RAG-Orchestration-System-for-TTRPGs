"""The window between the app and Modron's graph (engine.py)."""
import pytest

import engine


class FakeGraph:
    """Sends the same kinds of news as the real graph."""
    def __init__(self, *news, error=None):
        self.news, self.error, self.inputs = news, error, None

    async def astream(self, inputs, stream_mode):
        self.inputs = inputs
        for item in self.news:
            yield item
        if self.error:
            raise self.error


@pytest.fixture
def ask(monkeypatch):
    """Ask a question using a fake graph. Returns the result and every status shown."""
    async def run(graph, memory=None):
        monkeypatch.setattr(engine, "graph", graph)
        shown = []

        async def show_status(text):
            shown.append(text)
        return await engine.ask("How do I grapple?", memory or {}, show_status), shown
    return run


async def test_last_values_are_the_result(ask):
    result, _ = await ask(FakeGraph(("values", {"draft_response": ""}), ("values", {"draft_response": "Answer"})))
    assert result == {"draft_response": "Answer"}


async def test_status_is_shown_once_when_a_worker_starts(ask):
    _, shown = await ask(FakeGraph(
        ("tasks", {"name": "retriever", "input": {}}),
        ("tasks", {"name": "retriever", "result": {}}),  # Finished: show nothing
        ("tasks", {"name": "memory", "input": {}}),      # No text for this worker
    ))
    assert shown == [engine.STATUS_TEXTS["retriever"]]


async def test_memory_is_passed_to_the_graph(ask):
    graph = FakeGraph()
    await ask(graph, {"recent_history": ["User: hi"], "chat_summary": "They play D&D"})
    assert graph.inputs == {"user_query": "How do I grapple?", "recent_history": ["User: hi"],
                            "chat_summary": "They play D&D"}


async def test_a_crash_becomes_none(ask):
    result, _ = await ask(FakeGraph(error=RuntimeError("Gemini exploded")))
    assert result is None


def test_every_status_belongs_to_a_real_worker():
    """A renamed worker would silently lose its message."""
    assert set(engine.STATUS_TEXTS) <= set(engine.graph.get_graph().nodes)
