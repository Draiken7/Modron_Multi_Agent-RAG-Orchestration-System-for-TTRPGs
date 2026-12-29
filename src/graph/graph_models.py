# v1 Imports
from langchain.chat_models import init_chat_model
from langchain_core.runnables import RunnableWithFallbacks

from src.modron_logger import get_graph_logger

# v1 Code
logger = get_graph_logger(__name__)


DEFAULT_PROVIDER = "google_genai"

# For each provider: a fast model for small jobs, and a strong one for careful work.
PROVIDER_MODELS = {
    "google_genai": {"fast": "gemini-3.1-flash-lite", "strong": "gemini-3.5-flash-lite"},
}


class ModelWithBackup(RunnableWithFallbacks):
    """
    A model that passes the work to a backup model when it fails.
    """
    def with_structured_output(self, schema):
        main = self.runnable.with_structured_output(schema)
        backups = [model.with_structured_output(schema) for model in self.fallbacks]
        return main.with_fallbacks(backups)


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

    # def _create_model(self, role: str):
    #     """
    #     Create the default model for a role ("fast" or "strong"), using the key from .env.
    #     """
    #     model_name = PROVIDER_MODELS[DEFAULT_PROVIDER][role]
    #     options = {"model_provider": DEFAULT_PROVIDER, "timeout": 15, "max_retries": 2}
        
    #     # The replaceable model below is only built when it is first used.
    #     # Building a plain one now makes a missing key fail at startup instead.
    #     init_chat_model(model_name, **options)
        
        
    #     return init_chat_model(
    #         model_name,
    #         configurable_fields=("model", "model_provider", "api_key"),
    #         config_prefix=role,
    #         **options,
    #     )
        
    
    def _create_model(self, role: str):
        """
        Create the model for a role ("fast" or "strong"), with the other model as its backup.
        """
        backup_role = "strong" if role == "fast" else "fast"
        models = PROVIDER_MODELS[DEFAULT_PROVIDER]

        main = self._build_model(models[role], role, tries=1)
        backup = self._build_model(models[backup_role], role, tries=2)
        return ModelWithBackup(runnable=main, fallbacks=[backup])

    def _build_model(self, model_name: str, role: str, tries: int):
        """
        Create one model, using the key from .env.
        """
        options = {"model_provider": DEFAULT_PROVIDER, "timeout": 15, "max_retries": tries}

        # The replaceable model below is only built when it is first used.
        # Building a plain one now makes a missing key fail at startup instead.
        init_chat_model(model_name, **options)

        return init_chat_model(
            model_name,
            configurable_fields=("model", "model_provider", "api_key"),
            config_prefix=role,
            **options,
        )