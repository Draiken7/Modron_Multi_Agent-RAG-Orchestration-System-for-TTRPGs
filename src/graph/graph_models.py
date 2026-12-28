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


class ModelManager:
    """
    Creates the AI Model Objects that Modron uses for various tasks, for any supported provider.
    """
    
    def __init__(self, provider: str = DEFAULT_PROVIDER, api_key: str = None):
        if provider not in PROVIDER_MODELS:
            raise ValueError(f"Unsupported provider: {provider}")
        
        logger.info("[SYSTEM] Summoning Models...")
        try:
            names = PROVIDER_MODELS[provider]
            self.fast = self._create_model(provider, names["fast"], api_key)
            self.strong = self._create_model(provider, names["strong"], api_key)
            logger.info(f"  [SYSTEM] ModelManager initialized for provider {provider} with fast model '{names['fast']}' and strong model '{names['strong']}'")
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

    def _create_model(self, provider: str, model_name: str, api_key: str = None):
        """
        Create one model. Without a key, the provider's key from .env is used.
        """
        options = {"temperature": 0.0, "max_retries": 2}
        if api_key:
            options["api_key"] = api_key
        return init_chat_model(model_name, model_provider=provider, **options)
