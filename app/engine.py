import sys
import logging

from pathlib import Path
from dotenv import load_dotenv

APP_FOLDER = Path(__file__).resolve().parent
sys.path.append(str(APP_FOLDER.parent))
load_dotenv(APP_FOLDER/".env")

# Above code also allows to actually find src module
from src.graph.graph_builder import build_graph
from src.graph.graph_database import DatabaseOP
from src.graph.graph_models import ModelManager


logger = logging.getLogger(__name__)


graph = build_graph(ModelManager(), DatabaseOP())
logger.info("[SYSTEM-app-engine] Modron is ready.")


# What the user sees while each of Modron's workers is busy
# What the user sees while each of Modron's workers is busy
STATUS_TEXTS = {
    "router": "Deciphering your words, adventurer...",
    "routercritic": "Divining which realm you speak of...",
    "retriever": "Delving into the ancient tomes...",
    "summarizer": "Comparing the laws of many realms...",
    "gamemaster": "Inscribing your answer upon the scroll...",
    "gmcritic": "Weighing every word against the sacred laws...",
    "keyexpansion": "Lighting another torch and searching deeper...",
    "hyde": "Consulting the oracle...",
}


async def ask(question: str, memory:dict, show_status):
    """
    Send a question through to Modron and awaits response. Returns full result, or None if it fails.
    """
    try:
        result = None
        async for kind, data in graph.astream({"user_query": question, **memory}, stream_mode=["tasks", "values"]):
            if kind == "values":
                result = data
            elif "input" in data and data["name"] in STATUS_TEXTS:
                await show_status(STATUS_TEXTS[data["name"]])   
        return result
    except Exception as e:
        logger.exception(f"[SYSTEM-app-engine] Modron could not answer the question! {e}")
        return None
    