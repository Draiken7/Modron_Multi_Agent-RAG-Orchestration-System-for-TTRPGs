"""The list of chats in SQL, the chat limit, and chat names (crud.py, controllers.py, utils.py)."""
from datetime import datetime

import pytest

from controllers import can_use_chat
from crud import count_user_chats, delete_chat, get_chat, get_user_chats, record_chat, rename_chat
from settings import settings
from utils import make_chat_name


@pytest.mark.parametrize("text, expected", [
    ("Hello there", "Hello there"),
    ("  too   many\n spaces ", "too many spaces"),
    ("   ", "New Chat"),
    ("How does falling damage work in DnD?", "How does falling damage w..."),
    ("x" * 25, "x" * 25),
])
def test_chat_name(text, expected):
    assert make_chat_name(text) == expected


def test_first_message_creates_a_named_chat(session, user_id):
    assert record_chat("chat-1", user_id, "How do I grapple?", session)
    assert get_chat("chat-1", session).name == "How do I grapple?"


def test_next_message_keeps_the_name_and_updates_the_time(session, user_id):
    record_chat("chat-1", user_id, "First question", session)
    chat = get_chat("chat-1", session)
    chat.updated_at = datetime(2020, 1, 1)
    session.commit()

    record_chat("chat-1", user_id, "Second question", session)
    assert chat.name == "First question"
    assert chat.updated_at.year > 2020


def test_cannot_write_in_someone_elses_chat(session, user_id):
    record_chat("chat-1", user_id, "Mine", session)
    assert record_chat("chat-1", user_id + 1, "Let me in", session) is False


def test_chats_are_listed_newest_first(session, user_id):
    for number, name in enumerate(["old", "middle", "new"]):
        record_chat(name, user_id, name, session)
        get_chat(name, session).updated_at = datetime(2026, 1, number + 1)
        session.commit()
    assert [chat.name for chat in get_user_chats(user_id, session)] == ["new", "middle", "old"]


def test_search_ignores_capitals_and_treats_symbols_as_text(session, user_id):
    record_chat("a", user_id, "Dragon rules", session)
    record_chat("b", user_id, "100% cover", session)
    assert [chat.id for chat in get_user_chats(user_id, session, "dragon")] == ["a"]
    assert [chat.id for chat in get_user_chats(user_id, session, "%")] == ["b"]


def test_users_only_see_their_own_chats(session, user_id):
    record_chat("mine", user_id, "Mine", session)
    assert get_user_chats(user_id + 1, session) == []


def test_rename_keeps_the_place_in_the_list(session, user_id):
    record_chat("chat-1", user_id, "Old name", session)
    before = get_chat("chat-1", session).updated_at
    assert rename_chat("chat-1", "New name", session)
    chat = get_chat("chat-1", session)
    assert (chat.name, chat.updated_at) == ("New name", before)


def test_delete(session, user_id):
    record_chat("chat-1", user_id, "Hello", session)
    assert delete_chat("chat-1", session) is True
    assert get_chat("chat-1", session) is None
    assert count_user_chats(user_id, session) == 0


def test_rename_and_delete_report_a_missing_chat(session):
    assert rename_chat("nope", "Name", session) is False
    assert delete_chat("nope", session) is False


def test_chat_limit(session, user_id):
    for number in range(settings.max_chats):
        assert can_use_chat(user_id, f"chat-{number}", session)
        record_chat(f"chat-{number}", user_id, "Hello", session)

    assert can_use_chat(user_id, "one-too-many", session) is False
    assert can_use_chat(user_id, "chat-0", session) is True  # Old chats still work

    delete_chat("chat-0", session)
    assert can_use_chat(user_id, "one-too-many", session) is True


def test_cannot_use_someone_elses_chat(session, user_id):
    record_chat("chat-1", user_id, "Mine", session)
    assert can_use_chat(user_id + 1, "chat-1", session) is False
