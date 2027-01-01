from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_FOLDER = Path(__file__).resolve().parent
load_dotenv(APP_FOLDER / ".env")


class Settings(BaseSettings):
    """
    Every setting the app needs. A value in .env replaces the default written here.
    """
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    # Secrets: no default, so the app refuses to start without them
    google_api_key: SecretStr
    mongodb_uri: SecretStr
    chainlit_auth_secret: SecretStr

    # Normal settings
    database_uri: str = f"sqlite:///{(APP_FOLDER / 'db.sqlite3').as_posix()}"
    log_file: Path = APP_FOLDER / "logs" / "app.log"
    max_chats: int = 5
    app_env: str = "local"  # The Dockerfile changes this to "live"
    
    # Words that are in almost every rule, so sharing them proves nothing
    common_words: set[str] = set(
        "a all also an and any are as at be been but by can could do does for from get has have how if in into is it its "
        "may more must no not of on one only or other so than that the their them then there they this to up use uses "
        "using was what when which while who will with would you your".split()
    )


settings = Settings()