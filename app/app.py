import logging
import chainlit as cl

from settings import settings
from config import setupConfigurator
from controllers import login_signup, can_use_chat
from data_layer import ModronDataLayer
from engine import ask
from chat_store import load_memory, save_memory, save_health
from sources import add_sources

# Logger setup ----------------------------------------------------------------------------------------------------------------------------------------
# Define and ensure the log file path exists
settings.log_file.parent.mkdir(parents=True, exist_ok=True)

# Configure the global root logger
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
    handlers=[
        # Writes all logs to your specified file
        logging.FileHandler(settings.log_file, encoding="utf-8"),
        # Optional: Prints logs to the terminal at the same time
        logging.StreamHandler()
    ],
    force=True,
)
logging.getLogger("watchfiles").setLevel(logging.WARNING)

#-------------------------------------------------------------------------------------------------------------------------------------------------------


logger = logging.getLogger(__name__)

configObject = setupConfigurator()


def chat_allowed() -> bool:
    """
    Check whether the current user may use the current chat.
    """
    id = int(cl.user_session.get("user").metadata["id"])
    return can_use_chat(id=id, chat_id=cl.context.session.thread_id, session=configObject.session)


async def send_limit_warning():
    """
    Warn the user that they have exhausted their chat limit.
    """
    await cl.Message(
        content=f"**Quota reached:** you already have {settings.max_chats} saved chats. Delete one from the sidebar, then start a new chat.",
        author="System",
    ).send()
    

@cl.data_layer
def get_data_layer():
    """
    Tells Chainlit how to save and load Modron's users and chats.
    """
    return ModronDataLayer(session=configObject.session)


@cl.password_auth_callback
def auth_callback(email: str, password: str):
    """
    Handles Chainlit's login screen. 
    """
    user = login_signup(email=email, password=password, session=configObject.session)
    if user:
        return cl.User(identifier=email,
                       display_name=email.split("@")[0],
                       metadata={"id": user})
    return None


@cl.on_chat_start
async def start_chat():
    """
    Welcome Message after login to a new chat screen.
    """
    if not chat_allowed():
        await send_limit_warning()
        logger.warning(f"[SYSTEM-app-chatManagement] User {cl.user_session.get('user').identifier} attempted to start a new chat but has reached the limit of {settings.max_chats}.")
        return
    

    welcome_text = (
        "Greetings, adventurer!\n\n"
        "All variables are within acceptable parameters, and the grand cosmic order remains undisturbed (for the moment).\n"
        "How may I assist you today? Does your inquiry require sorting, calculation, or adherence to strict protocol?\n"
    )
        
    # Send the initial message using the 'modron' author 
    # to guarantee your custom SVG avatar appears.
    await cl.Message(
        content=welcome_text,
        author="modron" 
    ).send()


@cl.on_message
async def main(message: cl.Message):
    # # Create an empty Chainlit message object to hold our response
    # msg = cl.Message(content="", author="Modron")
    
    # # Send a temporary loading state to the UI
    # await msg.send()

    # Call the live Google API asynchronously 
    if not chat_allowed():
        await send_limit_warning()
        logger.warning(f"[SYSTEM-app-chatManagement] User {cl.user_session.get('user').identifier} attempted to send a message but has reached the limit of {settings.max_chats}.")
        return
    
    # a = time()
    # interaction = configObject.genai_client.interactions.create(
    #     model="gemini-3.5-flash-lite",
    #     input=message.content
    # )
    # b = time()
    # logger.info(f"[SYSTEM-app-genai] API Call Duration: {b - a}")
    # print(f"[SYSTEM-app-genai] API Call Duration: {b - a}")
    
    user_id, chat_id = int(cl.user_session.get("user").metadata["id"]), cl.context.session.thread_id
    memory = await load_memory(chat_id, user_id)
    
    status = cl.Message(content="Thinking...", author="Modron", type="system_message")
    await status.send()
    
    async def show_status(text: str):
        status.content = text
        await status.update()

    try:
        result, health = await ask(message.content, memory, show_status)
    finally:
        await status.remove()
    logger.info(f"[SYSTEM-app-health] {health}")
    
    if result is None:
        answer = "A gear has slipped in the great machine, and I could not finish your answer. Please ask me again in a moment."
    else:
        answer = add_sources(result["draft_response"], result["retrieved_docs"])
        await save_memory(chat_id=chat_id, id=user_id, recent_history=result["recent_history"], chat_summary=result["chat_summary"])
    
    # await cl.Message(
    #     content=answer,
    #     author="Modron",
    # ).send()
    
    reply = cl.Message(content=answer, author="Modron")
    await reply.send()
    if health:
        await save_health(reply.parent_id, health)

    # Update the Chainlit message with the actual API response
    # msg.content = interaction.output_text
    # await msg.update()
    
    # await cl.Message(
    #     content=interaction.output_text,
    #     author="Modron"
    # ).send()
    
    
@cl.on_chat_resume
async def resume_chat(thread):
    """
    Runs when the user opens a saved chat. Chainlit shows the old messages itself.
    """
    logger.info(f"[SYSTEM-app-chatManagement] Resuming chat {thread['id']} for user {cl.user_session.get('user').identifier}.")