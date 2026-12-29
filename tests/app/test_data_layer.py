"""What Chainlit calls to save and load users and chats (data_layer.py)."""
from types import SimpleNamespace

import chainlit.data.utils
import pytest

import data_layer
from crud import get_chat, record_chat
from settings import settings


@pytest.fixture
def layer(session, user_id, mongo, monkeypatch):
    """A data layer, with the test user logged in."""
    logged_in = SimpleNamespace(session=SimpleNamespace(user=SimpleNamespace(id=str(user_id))))
    monkeypatch.setattr(data_layer, "context", logged_in)
    monkeypatch.setattr(chainlit.data.utils, "context", logged_in)
    return data_layer.ModronDataLayer(session=session)


def step(text, type="user_message", step_id="m1", chat_id="chat-1", second=1):
    return {"id": step_id, "threadId": chat_id, "type": type, "output": text,
            "createdAt": f"2026-01-01T12:00:{second:02d}.000000Z"}


def sidebar(user_id, search=None):
    return SimpleNamespace(userId=str(user_id), search=search)


async def test_user_is_found_by_email(layer, user_id):
    user = await layer.get_user("borin@example.com")
    assert (user.id, user.metadata) == (str(user_id), {"id": user_id})
    assert await layer.get_user("nobody@example.com") is None


async def test_a_conversation_is_saved_and_can_be_reopened(layer):
    await layer.create_step(step("How do I grapple?"))
    await layer.create_step(step("Make a check.", type="assistant_message", step_id="m2", second=2))

    thread = await layer.get_thread("chat-1")
    assert thread["name"] == "How do I grapple?"
    assert thread["userIdentifier"] == "borin@example.com"
    assert [(s["type"], s["output"]) for s in thread["steps"]] == [
        ("user_message", "How do I grapple?"), ("assistant_message", "Make a check."),
    ]


async def test_progress_messages_are_not_saved(layer, mongo):
    await layer.create_step(step("Delving into the ancient tomes...", type="system_message"))
    assert mongo.data.count_documents({}) == 0


async def test_message_over_the_chat_limit_is_not_saved(layer, session, user_id, mongo):
    for number in range(settings.max_chats):
        record_chat(f"chat-{number}", user_id, "Hello", session)
    await layer.create_step(step("One more", chat_id="too-many"))
    assert get_chat("too-many", session) is None
    assert mongo.data.count_documents({}) == 0


async def test_sidebar_lists_and_searches_chats(layer, user_id):
    await layer.create_step(step("Dragon rules", chat_id="a"))
    await layer.create_step(step("Stress rules", chat_id="b", second=2))
    everything = await layer.list_threads(None, sidebar(user_id))
    found = await layer.list_threads(None, sidebar(user_id, "dragon"))
    assert {thread["id"] for thread in everything.data} == {"a", "b"}
    assert [thread["id"] for thread in found.data] == ["a"]


async def test_owner_is_reported_for_chainlits_permission_check(layer):
    await layer.create_step(step("Hello"))
    assert await layer.get_thread_author("chat-1") == "borin@example.com"
    assert await layer.get_thread_author("missing") == ""


async def test_rename_from_the_sidebar(layer, session, user_id):
    await layer.create_step(step("Hello"))
    await layer.update_thread("chat-1", name="  Borin's chat  ")
    assert get_chat("chat-1", session).name == "Borin's chat"

    # Chainlit also calls this itself for a first message, with a user_id. That must not rename.
    await layer.update_thread("chat-1", name="Automatic name", user_id=str(user_id))
    assert get_chat("chat-1", session).name == "Borin's chat"


async def test_delete_removes_the_chat_everywhere(layer, session, mongo):
    await layer.create_step(step("Hello"))
    await layer.delete_thread("chat-1")
    assert get_chat("chat-1", session) is None
    assert mongo.data.count_documents({}) == 0


async def test_chat_stays_listed_if_its_messages_could_not_be_deleted(layer, session, monkeypatch):
    await layer.create_step(step("Hello"))

    async def mongo_fails(chat_id, user_id):
        return False
    monkeypatch.setattr(data_layer, "delete_messages", mongo_fails)

    await layer.delete_thread("chat-1")
    assert get_chat("chat-1", session) is not None


async def test_missing_chat_does_not_crash(layer):
    assert await layer.get_thread("missing") is None
    await layer.delete_thread("missing")
