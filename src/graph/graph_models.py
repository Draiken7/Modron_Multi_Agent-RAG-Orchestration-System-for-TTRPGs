from langchain_ollama import ChatOllama
from langchain_google_genai import ChatGoogleGenerativeAI


from src.env import PersistentVars

import time

class TimeLimitedModel(ChatGoogleGenerativeAI):
    """Enforces a delay before each call to keep Gemma 4 under 16K TPM."""
    delay_seconds: float = 12.0

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        time.sleep(self.delay_seconds)
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        import asyncio
        await asyncio.sleep(self.delay_seconds)
        return await super()._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)

class ModelManager:
    """
    Model manager to customize models used for this system. Simply saves and returns a langchain supported model object
    """
    def __init__ (self):
        self.router = None# Model for the Query cleaning and system guessing
        self.rcritic = None# Critic model for router
        self.summarizer = None# Model to run the summarization chain in case of phase 1 routing failure
        self.gm = None # Model that acts as the GM to answer the query with retieved context
        self.gmcritic = None # Critic model for gm
        self.memory = None # Model that summarizes the recent chat for long term memory
        self.systemca = None # Re-guesses the Systems for better retrieval. IDEALLY SHOULD BE A BETTER MODEL THAN THE ROUTER.
        self.keyexpansion = None # Geenrates a list of keyword (jargon) for better retrieval
        self.hyde = None # A hallucination generation model for keyword (jargon) and system infusion. IDEALLY SHOULD BE AN EXPENSIVE MODEL USED AS A FINAL TRY BEFORE GRACEFUL FAILURE.

        
        # Initializations
        with open(PersistentVars.LOG_FILE, "a", encoding='utf-8') as log_file:
            print("[SYSTEM] Summoning Models...", file=log_file)
            try:
                # self.router = ChatOllama(model='qwen3:8b', temperature=0.0)
                # self.router = ChatGoogleGenerativeAI(
                #         # model="gemma-4-26b-it",  # The standard naming convention for Gemma instruct models
                #         model="gemini-3-flash-live",
                #         temperature=0.0,         # Kept at 0.0 for deterministic evaluation
                #         max_retries=2
                #     )
                # self.rcritic = ChatOllama(model='qwen3.5:4b', temperature=0.0, keep_alive='0')
                # self.summarizer = ChatOllama(model='llama3.1:8b', temperature=0.3, keep_alive='0')
                # self.rcritic = self.router
                # self.rcritic = ChatGoogleGenerativeAI(model="gemini-3-flash-live", temperature=0.0)
                # self.summarizer = self.router
                # self.gm = self.router
                # self.gmcritic = self.router
                # self.memory = self.router
                # self.systemca = self.router
                # self.keyexpansion = self.systemca
                # self.hyde = self.router
                
                
                
                
                self.router = ChatGoogleGenerativeAI(
                    # model="gemma-4-26b-it",  # The standard naming convention for Gemma instruct models
                    model="gemini-3.1-flash-lite",
                    temperature=0.0,         # Kept at 0.0 for deterministic evaluation
                    max_retries=2
                )
                self.memory = self.router
                self.summarizer = self.router
                
                self.rcritic = ChatGoogleGenerativeAI(
                    # model="gemma-4-26b-it",  # The standard naming convention for Gemma instruct models
                    model="gemini-3.5-flash-lite",
                    temperature=0.0,         # Kept at 0.0 for deterministic evaluation
                    max_retries=2
                )
                self.systemca = self.rcritic
                self.keyexpansion = self.rcritic
                self.gmcritic = self.rcritic
                
                # Rate-limited Gemma model wrapper (12s delay between calls keeps 4 retries at 48s spread)
                self.gm = TimeLimitedModel(
                    model="gemma-4-26b-a4b-it",
                    temperature=0.0,
                    max_retries=2,
                    delay_seconds=15.0
                )
                self.hyde = self.gm
                print("  [SYSTEM] Models Ready.", file=log_file)
            except Exception as e:
                print(f"  --[SYSTEM ERROR] Model Initialization failed: {e}", file=log_file)
        