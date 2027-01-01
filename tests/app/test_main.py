"""What happens when a user logs in, opens a chat and sends a message (app.py)."""
from types import SimpleNamespace

import pytest

import app as modron_app
import chat_store
from crud import record_chat
from settings import settings


class FakeMessage:
    """Records what would appear on the user's screen."""
    screen = []
    parent_id = "run-1"  # Chainlit's id for the whole question

    def __init__(self, content, author=None, type="assistant_message"):
        self.content, self.author, self.type = content, author, type

    async def send(self):
        FakeMessage.screen.append(self)

    async def update(self):
        pass

    async def remove(self):
        FakeMessage.screen.remove(self)


@pytest.fixture
def screen(session, user_id, mongo, health_charts, monkeypatch):
    """Log the test user in and open chat-1. Returns the messages on the screen."""
    FakeMessage.screen = []
    user = SimpleNamespace(identifier="borin@example.com", metadata={"id": str(user_id)})
    monkeypatch.setattr(modron_app.configObject, "session", session)
    monkeypatch.setattr(modron_app.cl, "Message", FakeMessage)
    monkeypatch.setattr(modron_app.cl, "user_session", {"user": user})
    monkeypatch.setattr(modron_app.cl, "context", SimpleNamespace(session=SimpleNamespace(thread_id="chat-1")))
    return FakeMessage.screen


@pytest.fixture
def modron(monkeypatch):
    """Choose what Modron answers, and see the memory it was given."""
    def reply_with(result, health={"outcome": "answered"}):
        given = []

        async def ask(question, memory, show_status):
            given.append(memory)
            await show_status("Working...")
            if isinstance(result, Exception):
                raise result
            return result, health
        monkeypatch.setattr(modron_app, "ask", ask)
        return given
    return reply_with


def fill_all_chats(session, user_id):
    for number in range(settings.max_chats):
        record_chat(f"full-{number}", user_id, "Hello", session)


ANSWER = {"draft_response": "1d6 per 10 feet", "retrieved_docs": [], "recent_history": ["User: q", "AI: a"], "chat_summary": "D&D"}


async def test_answer_is_shown_and_the_status_disappears(screen, modron):
    modron(ANSWER)
    await modron_app.main(FakeMessage("How does falling work?"))
    assert [message.content for message in screen] == ["1d6 per 10 feet"]


async def test_health_is_saved_with_the_same_id_as_the_thumbs(screen, modron, health_charts):
    modron(ANSWER)
    await modron_app.main(FakeMessage("How does falling work?"))
    assert list(health_charts.find()) == [{"_id": "run-1", "app_env": "local", "outcome": "answered"}]


async def test_a_question_that_crashed_is_recorded_too(screen, modron, health_charts):
    modron(None, health={"outcome": "crashed"})
    await modron_app.main(FakeMessage("Hello"))
    assert health_charts.find_one()["outcome"] == "crashed"


async def test_user_gets_the_answer_even_if_health_cannot_be_saved(screen, modron, broken_mongo):
    modron(ANSWER)
    await modron_app.main(FakeMessage("First"))
    modron(ANSWER, health=None)
    await modron_app.main(FakeMessage("Second"))
    assert [message.content for message in screen] == ["1d6 per 10 feet"] * 2


async def test_memory_is_saved_and_used_for_the_next_question(screen, modron, user_id, mongo):
    mongo.data.insert_one({"_id": "chat-1", "user_id": user_id, "messages": []})
    given = modron(ANSWER)
    await modron_app.main(FakeMessage("First"))
    await modron_app.main(FakeMessage("Second"))
    assert given[0] == {"recent_history": [], "chat_summary": ""}
    assert given[1] == {"recent_history": ["User: q", "AI: a"], "chat_summary": "D&D"}


async def test_failure_shows_an_apology_and_keeps_the_old_memory(screen, modron, user_id, mongo):
    mongo.data.insert_one({"_id": "chat-1", "user_id": user_id, "summary": "Keep me"})
    modron(None)
    await modron_app.main(FakeMessage("Hello"))
    assert "ask me again" in screen[0].content
    assert (await chat_store.load_memory("chat-1", user_id))["chat_summary"] == "Keep me"


async def test_status_disappears_even_when_the_user_presses_stop(screen, modron):
    modron(RuntimeError("stopped"))
    with pytest.raises(RuntimeError):
        await modron_app.main(FakeMessage("Hello"))
    assert screen == []


async def test_full_user_is_warned_and_modron_is_not_asked(screen, modron, session, user_id):
    fill_all_chats(session, user_id)
    given = modron(ANSWER)
    await modron_app.main(FakeMessage("Hello"))
    assert "Quota reached" in screen[0].content
    assert given == []


async def test_new_chat_starts_with_a_greeting_or_the_limit_warning(screen, session, user_id):
    await modron_app.start_chat()
    assert "Greetings" in screen[0].content
    fill_all_chats(session, user_id)
    await modron_app.start_chat()
    assert "Quota reached" in screen[1].content


def test_login_screen(screen):
    user = modron_app.auth_callback("elara@example.com", "secret")
    assert (user.identifier, user.display_name) == ("elara@example.com", "elara")
    assert modron_app.auth_callback("elara@example.com", "wrong") is None
