import sys
import logging
from time import perf_counter as time

from settings import APP_FOLDER


sys.path.append(str(APP_FOLDER.parent))

# Above code also allows to actually find src module
from src.graph.graph_builder import build_graph
from src.graph.graph_database import DatabaseOP
from src.graph.graph_models import ModelManager
from health import HealthRecorder, build_health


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
   

async def ask(question: str, memory: dict, show_status):
    """
    Send a question through Modron. Returns the full result (None if it fails) and the question's health.
    """
    recorder = HealthRecorder()
    started, worker_seconds = {}, {}
    start = time()
    try:
        result = None
        async for kind, data in graph.astream(
            {"user_query": question, **memory},
            {"callbacks": [recorder]},
            stream_mode=["tasks", "values"],
        ):
            if kind == "values":
                result = data
            elif "input" in data:  # A worker starts
                started[data["id"]] = time()
                if data["name"] in STATUS_TEXTS:
                    await show_status(STATUS_TEXTS[data["name"]])
            else:  # A worker finished
                name = data["name"]
                worker_seconds[name] = worker_seconds.get(name, 0) + time() - started[data["id"]]
    except Exception as e:
        logger.exception(f"[SYSTEM-app-engine] Modron could not answer the question! {e}")
        result = None

    return result, build_health(result, time() - start, worker_seconds, recorder) 