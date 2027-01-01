from datetime import datetime, timezone

from pymongo import AsyncMongoClient
import logging

from settings import settings


logger = logging.getLogger(__name__)

client = AsyncMongoClient(settings.mongodb_uri.get_secret_value())
chats = client["modron"]["chats"]
question_health = client["modron"]["question_health"]


async def save_message(chat_id: str, user_id: int, message_id: str, role: str, text: str, timestamp: datetime, run_id: str = None) -> bool:
    """
    Save each message with proper id, role and text to the particular users particular chat.
    """
    try:
        message  = {
            "id": message_id,
            "role": role,
            "text": text,
            "timestamp": timestamp,
            "run_id": run_id,
        }
        
        await chats.update_one(
            {"_id": chat_id, "user_id": user_id},
            {
                "$setOnInsert": {"summary": "", "summarized_upto": 0},
                "$push": {"messages": message}
            },
            upsert=True,
        )
        logger.info(f"[SYSTEM-app-mongo] Saved message {message_id} for chat {chat_id} and user {user_id}.")
        return True
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error saving message {message_id} for chat {chat_id} and user {user_id}: {e}")
        return False
    
    
async def load_messages(chat_id: str, user_id: int) -> list:
    """
    Load messages. Get a chat's messages, oldest first.
    """
    try:
        chat = await chats.find_one({"_id": chat_id, "user_id": user_id})
        if chat is None:
            logger.warning(f"[SYSTEM-app-mongo] No messages found for chat {chat_id} and user {user_id}.")
            return []
        return sorted(chat['messages'], key=lambda x: x['timestamp'])
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error loading messages for chat {chat_id} and user {user_id}: {e}")
        return []
    

async def delete_messages(chat_id: str, user_id: int) -> bool:
    """
    Delete a chat's document, with all its messages. Return False if MongoDB fails.
    """
    try:
        await chats.delete_one({"_id": chat_id, "user_id": user_id})
        logger.info(f"[SYSTEM-app-mongo] Deleted messages for chat {chat_id} and user {user_id}.")
        return True
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error deleting messages for chat {chat_id} and user {user_id}: {e}")
        return False


async def load_memory(chat_id: str, id: int) -> dict:
    """
    Get what Modron remembers about a chat: the last few turns and a summary of the older ones.
    """
    memory = {"recent_history": [], "chat_summary": ""}
    
    try:
        chat = await chats.find_one({"_id": chat_id, "user_id": id})
        if chat is not None:
            memory["chat_summary"] = chat.get("summary", "")
            memory["recent_history"] = chat.get("recent_history", [])
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error loading memory for chat {chat_id} and user {id}: {e}")
    return memory


async def save_memory(chat_id: str, id: int, recent_history: list, chat_summary: str) -> bool:
    """
    Update the memory to contain recent chat and summary for Modron enginer only. 
    """
    try:
        await chats.update_one(
            {"_id": chat_id, "user_id": id},
            {"$set": {"recent_history": recent_history, "summary": chat_summary}},
        )
        logger.info(f"[SYSTEM-app-mongo] Saved memory for chat {chat_id} and user {id}.")
        return True
    
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error saving memory for chat {chat_id} and user {id}: {e}")
        return False


async def update_feedback(run_id: str, change: dict) -> bool:
    """
    Change the thumbs up or down of one answer. Return False if the answer was not found or MongoDB fails.
    """
    try:
        result = await chats.update_one({"messages.run_id": run_id}, change)
        if result.matched_count == 0:
            logger.warning(f"[SYSTEM-app-mongo] No answer from run {run_id} found for this feedback.")
            return False
        logger.info(f"[SYSTEM-app-mongo] Updated feedback for run {run_id}.")
        return True
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error updating feedback for run {run_id}: {e}")
        return False


async def save_feedback(run_id: str, value: int, comment: str) -> bool:
    """
    Save a thumbs up (1) or down (0), with an optional comment.
    """
    return await update_feedback(run_id, {"$set": {"messages.$.feedback": {"value": value, "comment": comment}}})


async def remove_feedback(run_id: str) -> bool:
    """
    Remove a thumbs up or down.
    """
    return await update_feedback(run_id, {"$unset": {"messages.$.feedback": ""}})


async def save_health(run_id: str, health: dict) -> bool:
    """
    Save the health chart of one question, under the same id as its thumbs up or down.
    """
    try:
        await question_health.insert_one({"_id": run_id, "app_env": settings.app_env, **health})
        logger.info(f"[SYSTEM-app-mongo] Saved the health of run {run_id}.")
        return True
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error saving the health of run {run_id}: {e}")
        return False


async def load_health(app_env: str) -> list[dict]:
    """
    Load the health charts of "live" or "local" questions, oldest first.
    """
    try:
        return await question_health.find({"app_env": app_env}).sort("asked_at", 1).to_list()
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error loading the {app_env} health charts: {e}")
        return []


async def load_votes() -> dict:
    """
    Load every thumbs up (1) and down (0), as {run id: vote}. The text of the messages is never fetched.
    """
    try:
        voted = chats.find({"messages.feedback": {"$exists": True}}, {"messages.run_id": 1, "messages.feedback": 1})
        votes = {}
        for chat in await voted.to_list():
            for message in chat["messages"]:
                if message.get("feedback"):
                    votes[message["run_id"]] = message["feedback"]["value"]
        return votes
    except Exception as e:
        logger.error(f"[SYSTEM-app-mongo] Error loading the votes: {e}")
        return {}