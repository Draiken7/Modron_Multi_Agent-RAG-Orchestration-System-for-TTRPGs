# v1 Imports
from langchain.chat_models import init_chat_model

from src.modron_logger import get_graph_logger

# v1 Code
logger = get_graph_logger(__name__)


DEFAULT_PROVIDER = "google_genai"

# For each provider: a fast model for small jobs, and a strong one for careful work.
PROVIDER_MODELS = {
    "google_genai": {"fast": "gemini-3.1-flash-lite", "strong": "gemini-3.5-flash-lite"},
}


def get_model_config(provider: str, api_key: str) -> dict:
    """
    Config to get each user's own procider and key for each quesiton.
    """
    if provider not in PROVIDER_MODELS:
        raise ValueError(f"Unsupported Provider: {provider}")
    
    choices = {}
    for role, model_name in PROVIDER_MODELS[provider].items():
        choices[f"{role}_model"] = model_name
        choices[f"{role}_model_provider"] = provider
        choices[f"{role}_api_key"] = api_key
        
    return {"configurable": choices}
    

class ModelManager:
    """
    Creates the AI Model Objects that Modron uses for various tasks, for any supported provider. Each one can be changed per question.
    """
    
    def __init__(self):
        logger.info("[SYSTEM] Summoning Models...")
        try:
            self.fast = self._create_model("fast")
            self.strong = self._create_model("strong")
        except Exception as e:
            logger.error(f"  --[SYSTEM ERROR] Model Initialization failed: {e}")
            raise

        # Small, frequent jobs
        self.router = self.fast          # Cleans the question and guesses the game
        self.summarizer = self.fast      # Gives a general answer when the game is unclear
        self.memory = self.fast          # Summarizes older turns
        self.keyexpansion = self.fast    # Suggests extra search words
        self.gmcritic = self.fast        # Checks the answer against the rules

        # Jobs that need more care
        self.gm = self.strong            # Writes the answer
        self.rcritic = self.strong       # Checks the router's work
        self.systemca = self.strong      # Guesses the game again when the first guess failed
        self.hyde = self.strong          # Last attempt at finding the right rules

        logger.info("  [SYSTEM] Models Ready.")

    def _create_model(self, role: str):
        """
        Create the default model for a role ("fast" or "strong"), using the key from .env.
        """
        model_name = PROVIDER_MODELS[DEFAULT_PROVIDER][role]
        options = {"model_provider": DEFAULT_PROVIDER, "temperature": 0.0, "max_retries": 2}
        
        # The replaceable model below is only built when it is first used.
        # Building a plain one now makes a missing key fail at startup instead.
        init_chat_model(model_name, **options)
        
        
        return init_chat_model(
            model_name,
            configurable_fields=("model", "model_provider", "api_key"),
            config_prefix=role,
            **options,
        )