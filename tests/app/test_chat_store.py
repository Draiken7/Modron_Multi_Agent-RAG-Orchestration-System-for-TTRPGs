"""Messages and memory in MongoDB (chat_store.py)."""
from datetime import datetime

import chat_store

EMPTY_MEMORY = {"recent_history": [], "chat_summary": ""}


async def save(message_id, text, minute=0, chat_id="chat-1", user_id=1):
    return await chat_store.save_message(chat_id, user_id, message_id, "user", text, datetime(2026, 1, 1, 12, minute))


async def test_messages_come_back_oldest_first(mongo):
    await save("m2", "second", minute=2)
    await save("m1", "first", minute=1)
    messages = await chat_store.load_messages("chat-1", 1)
    assert [message["text"] for message in messages] == ["first", "second"]


async def test_another_user_gets_nothing(mongo):
    await save("m1", "private")
    assert await chat_store.load_messages("chat-1", 2) == []
    assert await chat_store.load_memory("chat-1", 2) == EMPTY_MEMORY


async def test_new_chat_has_an_empty_memory(mongo):
    assert await chat_store.load_memory("chat-1", 1) == EMPTY_MEMORY


async def test_memory_is_replaced_and_messages_are_kept(mongo):
    await save("m1", "Hello")
    await chat_store.save_memory("chat-1", 1, ["User: old"], "")
    await chat_store.save_memory("chat-1", 1, ["User: new"], "They play D&D")

    assert await chat_store.load_memory("chat-1", 1) == {
        "recent_history": ["User: new"], "chat_summary": "They play D&D",
    }
    assert len(await chat_store.load_messages("chat-1", 1)) == 1


async def test_delete_only_works_for_the_owner(mongo):
    await save("m1", "Hello")
    await chat_store.delete_messages("chat-1", 2)
    assert len(await chat_store.load_messages("chat-1", 1)) == 1
    await chat_store.delete_messages("chat-1", 1)
    assert await chat_store.load_messages("chat-1", 1) == []


async def test_nothing_crashes_when_mongodb_is_down(broken_mongo):
    assert await save("m1", "Hello") is False
    assert await chat_store.load_messages("chat-1", 1) == []
    assert await chat_store.delete_messages("chat-1", 1) is False
    assert await chat_store.load_memory("chat-1", 1) == EMPTY_MEMORY
    assert await chat_store.save_memory("chat-1", 1, [], "") is False
