import logging
from datetime import datetime, timezone

from chainlit.context import context
from chainlit.data.base import BaseDataLayer
from chainlit.data.utils import queue_until_user_message
from chainlit.types import PageInfo, PaginatedResponse
from chainlit.user import PersistedUser

from chat_store import client, save_message, load_messages, delete_messages, save_feedback, remove_feedback
from crud import get_user_by_email, record_chat, get_user_chats, get_chat, rename_chat, get_user_details, delete_chat
from controllers import can_use_chat

logger = logging.getLogger(__name__)

# Chainlit's message types, and the role we store for each one.
ROLES = {"user_message": "user", "assistant_message": "assistant"}

# The same table, the other way round: our role to Chainlit's type.
STEP_TYPES = {role: step_type for step_type, role in ROLES.items()}

class ModronDataLayer(BaseDataLayer):
    """
    Tells Chainlit how to save and load Modron's users and chats.
    Chainlit calls a message a "step" and a chat a "thread".
    """
    def __init__(self, session):
        self.session = session

    # --- Users ------------------------------------------------------------
    async def get_user(self, identifier):
        """Find a user by their identifier, which is their email."""
        user = get_user_by_email(identifier, self.session)
        if user is None:
            return None
        return PersistedUser(
            id=str(user.id),
            identifier=user.email,
            display_name=user.username,
            createdAt=user.created_at.isoformat(),
            metadata={"id": user.id},
        )


    async def create_user(self, user):
        """Our login already registers new users, so just look them up."""
        return await self.get_user(user.identifier)

    # --- Messages ---------------------------------------------------------
    @queue_until_user_message()
    async def create_step(self, step_dict):
        """Save one message: the chat's row in SQL, the text in Mongo."""
        role = ROLES.get(step_dict["type"])
        if role is None:
            return  # An internal step such as "run", not a message
        
        try: 
            chat_id = step_dict["threadId"]
            user_id = int(context.session.user.id)
            if not can_use_chat(user_id, chat_id, self.session):
                logger.warning(f"[SYSTEM-app-data] User {user_id} cannot use chat {chat_id} because the limit has been exhausted. Message not saved.")
                return
            text = step_dict["output"]
            # Chainlit sends the time as text ending in "Z", which means UTC.
            timestamp = datetime.fromisoformat(step_dict["createdAt"].replace("Z", "+00:00"))

            if role == "user" and not record_chat(chat_id, user_id, text, self.session):
                logger.error(f"[SYSTEM-app-data] Chat {chat_id} not recorded in SQL, so its message was not saved.")
                return
            await save_message(chat_id, user_id, step_dict["id"], role, text, timestamp, step_dict.get("parentId"))
        except Exception as e:
            logger.exception("[SYSTEM-app-data] Unexpected error while saving a message.")
            return


    async def update_step(self, step_dict):
        """Not needed: replies are sent once, already complete."""

    
    async def list_threads(self, pagination, filters):
        """List the user's chats for the sidebar."""
        threads = []
        try:
            for chat in get_user_chats(int(filters.userId), self.session, filters.search):
                threads.append({
                    "id": chat.id,
                    "name": chat.name,
                    "createdAt": chat.updated_at.replace(tzinfo=timezone.utc).isoformat(),
                    "userId": str(chat.user_id),
                    "userIdentifier": None,
                    "tags": [],
                    "metadata": {},
                    "steps": [],
                    "elements": [],
                })
        except Exception as e:
            logger.exception(f"[SYSTEM-app-data] Unexpected error while listing threads. ::{e}")
            
        return PaginatedResponse(
            data=threads,
            pageInfo=PageInfo(hasNextPage=False, startCursor=None, endCursor=None),
        )


    async def get_thread(self, thread_id):
        """Load one chat with all its messages."""
        try:
            chat = get_chat(thread_id, self.session)
            if chat is None:
                return None
            
            owner_email = await self.get_thread_author(thread_id)
            steps = []
            for message in await load_messages(chat.id, chat.user_id):
                run_id = message.get("run_id")
                if run_id and message["role"] == "assistant" and steps: # "steps" is empty for the greeting
                    steps.append(self._make_run(run_id=run_id, thread_id=thread_id, message=message))
                else:
                    run_id = None
                steps.append({
                    "id": message["id"],
                    "threadId": thread_id,
                    "parentId": run_id,
                    "name": "Modron" if message["role"] == "assistant" else owner_email.split("@")[0],
                    "type": STEP_TYPES[message["role"]],
                    "output": message["text"],
                    "createdAt": message["timestamp"].replace(tzinfo=timezone.utc).isoformat(),
                    "metadata": {},
                })

            return {
                "id": chat.id,
                "name": chat.name,
                "createdAt": chat.updated_at.replace(tzinfo=timezone.utc).isoformat(),
                "userId": str(chat.user_id),
                "userIdentifier": owner_email,
                "tags": [],
                "metadata": {},
                "steps": steps,
                "elements": [],
            }
        except Exception as e:
            logger.exception(f"[SYSTEM-app-data] Unexpected error while getting thread {thread_id}. ::{e}")
            return None


    async def get_thread_author(self, thread_id):
        """Return the email of the chat's owner. Chainlit uses it as a permission check."""
        chat = get_chat(thread_id, self.session)
        if chat is None:
            return ""
        owner = get_user_details(chat.user_id, self.session)
        return owner.email if owner else ""


    async def update_thread(self, thread_id, name=None, user_id=None, metadata=None, tags=None):
        """Rename a chat from the sidebar."""
        # Chainlit also calls this for a chat's first message, with a user_id. Already handled the first naming.
        if name and user_id is None:
            return rename_chat(thread_id, name.strip()[:100], self.session)


    async def delete_thread(self, thread_id):
        """Delete a chat from Mongo, then from SQL."""
        chat = get_chat(thread_id, self.session)
        if chat is None:
            logger.warning(f"[SYSTEM-app-data] Attempted to delete non-existent chat {thread_id}.")
            return
        if await delete_messages(chat_id=thread_id, user_id=chat.user_id):
            logger.info(f"[SYSTEM-app-data] Deleted messages for chat {thread_id}.")
            delete_chat(thread_id, self.session)

    # --- Thumbs up and down -----------------------------------------------
    # An answer has at most one vote, so the vote uses its run's id as its own id.
    async def upsert_feedback(self, feedback):
        """Save or change a thumbs up or down."""
        if not await save_feedback(feedback.forId, feedback.value, feedback.comment or ""):
            raise RuntimeError("Your feedback could not be saved.")  # Chainlit tells the user
        return feedback.forId


    async def delete_feedback(self, feedback_id):
        """Remove a thumbs up or down."""
        return await remove_feedback(feedback_id)

    
    @staticmethod
    def _make_run(run_id, thread_id, message):
        """
        Rebuild the "run" that produced an answer. Chainlit only shows the thumbs on answers inside a run.
        """
        feedback = message.get("feedback")
        return {
            "id": run_id,
            "threadId": thread_id,
            "parentId": None,
            "name": "on_message",
            "type": "run",
            "output": "",
            "createdAt": message["timestamp"].replace(tzinfo=timezone.utc).isoformat(),
            "metadata": {},
            "feedback": {"id": run_id, "forId": run_id, **feedback} if feedback else None,
        }
     
    # --- To be written next -----------------------------------------------

    # --- Not used by Modron, but Chainlit requires them -------------------
    async def delete_step(self, step_id):
        pass

    async def create_element(self, element):
        pass

    async def get_element(self, thread_id, element_id):
        return None

    async def delete_element(self, element_id, thread_id=None):
        pass

    async def get_favorite_steps(self, user_id):
        return []

    async def build_debug_url(self):
        return ""

    async def close(self):
        """Chainlit calls this once, when the server stops."""
        try:
            await client.close()
            logger.info("[SYSTEM-app-mongo] MongoDB connection closed.")
        except Exception as e:
            logger.error(f"[SYSTEM-app-mongo] Error closing MongoDB connection: {e}")
