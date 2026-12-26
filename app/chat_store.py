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
    # logger.error(f"[SYSTEM-app-mongo] Error connecting to MongoDB at {datetime.now()}: {e}\n")
    
# if client is None:
#     logger.error(f"[SYSTEM-app-mongo] MongoDB client is None. Check your MONGODB_URI in.\n")
    

async def save_message(chat_id: str, user_id: int, message_id: str, role: str, text: str) -> None:
    """
    Save each message with proper id, role and text to the particular users particular chat.
    """
    message  = {
        "id": message_id,
        "role": role,
        "text": text,
        "timestamp": datetime.now(timezone.utc)
    }
    
    await chats.update_one(
        {"_id": chat_id, "user_id": user_id},
        {
            "$setOnInsert": {"summary": "", "summarized_upto": 0},
            "$push": {"messages": message}
        },
        upsert=True,
    )