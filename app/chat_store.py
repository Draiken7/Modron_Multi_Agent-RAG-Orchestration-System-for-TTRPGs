import os
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime, timezone

from pymongo import AsyncMongoClient
import logging


load_dotenv(Path(__file__).with_name(".env"))

logger = logging.getLogger(__name__)

client = AsyncMongoClient(os.environ.get("MONGODB_URI"))
chats = client["modron"]["chats"]


async def save_message(chat_id: str, user_id: int, message_id: str, role: str, text: str, timestamp: datetime) -> bool:
    """
    Save each message with proper id, role and text to the particular users particular chat.
    """
    try:
        message  = {
            "id": message_id,
            "role": role,
            "text": text,
            "timestamp": timestamp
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