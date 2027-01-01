import logging

from langchain_core.callbacks import BaseCallbackHandler

from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class HealthRecorder(BaseCallbackHandler):
    """
    Counts the AI calls of one question. LangChain calls these functions by itself.
    """
    def __init__(self):
        self.ai_calls = 0
        self.failed_calls = 0
        self.tokens = 0
        self.workers = {}  # Which worker made each call
    
        
    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        """
        An AI call begins.
        """
        self.ai_calls += 1
        self.workers[run_id] = (metadata or {}).get("langgraph_node", "unknown")
    
        
    def on_llm_end(self, response, **kwargs):
        """
        An AI call succeeded. Add up the tokens it used.
        """
        try:
            usage = response.generations[0][0].message.usage_metadata or {}
            self.tokens += usage.get("total_tokens", 0)
        except Exception as e:
            logger.error(f"[SYSTEM-app-health] Could not read the tokens of an AI call: {e}")
    
    
    def on_llm_error(self, error, *, run_id, **kwargs):
        """
        An AI call failed. The backup model usually takes over.
        """
        self.failed_calls += 1
        worker = self.workers.get(run_id, "unknown")
        logger.warning(f"[SYSTEM-app-health] An AI call by '{worker}' failed: {type(error).__name__}")
        
        
def get_outcome(result: dict) -> str:
    """
    Say in one word how a question ended. "result" is None if the graph crashed.
    """
    if result is None:
        return "crashed"
    if result.get("phase_2_retries", 0) == 0:  # The Game Master never ran
        return "game_unclear"
    return "answered" if result.get("phase_2_passed") else "gave_up"


def build_health(result: dict, seconds: float, worker_seconds: dict, recorder: HealthRecorder) -> dict:
    """
    Fill in the health chart of one question, or return None if that fails. It never contains the question or the answer.
    """
    try:
        return {
            "asked_at": datetime.now(timezone.utc),
            "outcome": get_outcome(result),
            "seconds": round(seconds, 2),
            "worker_seconds": {name: round(value, 2) for name, value in worker_seconds.items()},
            "answer_attempts": (result or {}).get("phase_2_retries", 0),
            "ai_calls": recorder.ai_calls,
            "failed_calls": recorder.failed_calls,
            "tokens": recorder.tokens,
        }
    except Exception as e:
        logger.exception(f"[SYSTEM-app-health] Could not fill in the health chart: {e}")
        return None