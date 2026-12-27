import logging
import chainlit as cl

from time import perf_counter as time

from pathlib import Path

from ipykernel import thread

from config import setupConfigurator
from controllers import login_signup, can_create_chat
from data_layer import ModronDataLayer

# Logger setup ----------------------------------------------------------------------------------------------------------------------------------------
# Define and ensure the log file path exists
LOG_FILE = Path(__file__).resolve().parent / "logs" / "app.log"
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

# Configure the global root logger
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
    handlers=[
        # Writes all logs to your specified file
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        # Optional: Prints logs to the terminal at the same time
        logging.StreamHandler()
    ],
    force=True,
)

#-------------------------------------------------------------------------------------------------------------------------------------------------------


logger = logging.getLogger(__name__)

configObject = setupConfigurator()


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
    user = cl.user_session.get("user")
    if can_create_chat(id = int(user.metadata.get("id")), session = configObject.session):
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
        
    else:
        # Create a button for them to manage their chats
        actions = [
            cl.Action(name="manage_chats", icon="message-circle-x", payload={"value": "delete the chat"}, label="Delete Chat", tooltip="Delete the Selected chat")
        ]
        
        await cl.Message(
            content=" WARNING! **Quota Reached:** You have hit your limit of 5 concurrent active campaigns!. You must delete an older chat session before starting a new one.",
            author="System",
            actions=actions
        ).send()


@cl.on_message
async def main(message: cl.Message):
    # # Create an empty Chainlit message object to hold our response
    # msg = cl.Message(content="", author="Modron")
    
    # # Send a temporary loading state to the UI
    # await msg.send()

    # Call the live Google API asynchronously 
    a = time()
    interaction = configObject.genai_client.interactions.create(
        model="gemini-3.5-flash-lite",
        input=message.content
    )
    b = time()
    logger.info(f"[SYSTEM-app-genai] API Call Duration: {b - a}")
    print(f"[SYSTEM-app-genai] API Call Duration: {b - a}")

    # Update the Chainlit message with the actual API response
    # msg.content = interaction.output_text
    # await msg.update()
    
    await cl.Message(
        content=interaction.output_text,
        author="Modron"
    ).send()
    
    
@cl.on_chat_resume
async def resume_chat(thread):
    """
    Runs when the user opens a saved chat. Chainlit shows the old messages itself.
    """
    logger.info(f"[SYSTEM-app-chatManagement] Resuming chat {thread['id']} for user {cl.user_session.get('user').identifier}.")