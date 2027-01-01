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
    assert await chat_store.save_feedback("m1", 1, "") is False
    assert await chat_store.remove_feedback("m1") is False
    assert await chat_store.save_health("run-1", {"seconds": 9.4}) is False
    assert await chat_store.load_health("live") == []
    assert await chat_store.load_votes() == {}


# --- Thumbs up and down -----------------------------------------------------------------
async def save_answers(*run_ids, chat_id="chat-1"):
    """Save one answer for each run."""
    for minute, run_id in enumerate(run_ids):
        await chat_store.save_message(
            chat_id, 1, f"answer-{run_id}", "assistant", f"Answer {run_id}", datetime(2026, 1, 1, 12, minute), run_id,
        )


async def votes(chat_id="chat-1"):
    """The vote on each answer of a chat. None means no vote."""
    return {m["run_id"]: m.get("feedback") for m in await chat_store.load_messages(chat_id, 1)}


async def test_a_vote_goes_only_on_the_chosen_answer(mongo):
    await save_answers("run-1", "run-2", "run-3")
    await save_answers("run-4", chat_id="chat-2")

    assert await chat_store.save_feedback("run-2", 0, "Wrong rule") is True

    assert await votes() == {"run-1": None, "run-2": {"value": 0, "comment": "Wrong rule"}, "run-3": None}
    assert await votes("chat-2") == {"run-4": None}


async def test_voting_never_changes_the_answer_itself(mongo):
    await save_answers("run-1")
    before = await chat_store.load_messages("chat-1", 1)
    await chat_store.save_feedback("run-1", 1, "")
    await chat_store.remove_feedback("run-1")
    assert await chat_store.load_messages("chat-1", 1) == before


async def test_a_second_vote_replaces_the_first(mongo):
    await save_answers("run-1")
    await chat_store.save_feedback("run-1", 0, "Wrong rule")
    await chat_store.save_feedback("run-1", 1, "")
    assert await votes() == {"run-1": {"value": 1, "comment": ""}}


async def test_removing_a_vote_leaves_the_other_votes(mongo):
    await save_answers("run-1", "run-2")
    await chat_store.save_feedback("run-1", 1, "")
    await chat_store.save_feedback("run-2", 0, "")
    assert await chat_store.remove_feedback("run-1") is True
    assert await votes() == {"run-1": None, "run-2": {"value": 0, "comment": ""}}


async def test_a_vote_on_an_unknown_answer_is_reported(mongo):
    await save_answers("run-1")
    assert await chat_store.save_feedback("missing", 1, "") is False
    assert await chat_store.remove_feedback("missing") is False
    assert await votes() == {"run-1": None}


async def test_memory_and_votes_do_not_disturb_each_other(mongo):
    await save_answers("run-1")
    await chat_store.save_feedback("run-1", 1, "")
    await chat_store.save_memory("chat-1", 1, ["User: hi"], "They play D&D")
    assert (await votes())["run-1"] == {"value": 1, "comment": ""}
    assert (await chat_store.load_memory("chat-1", 1))["recent_history"] == ["User: hi"]


# --- Question health --------------------------------------------------------------------
async def test_health_is_saved_under_the_id_of_its_question(health_charts):
    assert await chat_store.save_health("run-1", {"seconds": 9.4, "outcome": "answered"}) is True
    assert list(health_charts.find()) == [
        {"_id": "run-1", "app_env": "local", "seconds": 9.4, "outcome": "answered"},
    ]


async def test_live_and_local_charts_are_kept_apart(health_charts):
    for run_id, app_env, asked_at in [("new", "live", 2), ("old", "live", 1), ("mine", "local", 3)]:
        health_charts.insert_one({"_id": run_id, "app_env": app_env, "asked_at": asked_at})
    assert [chart["_id"] for chart in await chat_store.load_health("live")] == ["old", "new"]


async def test_votes_are_collected_from_every_chat(mongo):
    await save("m1", "A question")
    await save_answers("run-1", "run-2")
    await save_answers("run-3", chat_id="chat-2")
    await chat_store.save_feedback("run-2", 0, "Wrong")
    await chat_store.save_feedback("run-3", 1, "")
    assert await chat_store.load_votes() == {"run-2": 0, "run-3": 1}
