import logging
from config import settings

def configure_logger() -> logging.Logger:
    # Ensure directory exists before creating log handlers
    settings.setup_logging_directories()

    logger = logging.getLogger(settings.APP_NAME)
    logger.setLevel(logging.INFO)

    # File Handler using path from settings object
    file_handler = logging.FileHandler(settings.LOG_FILE_PATH, encoding="utf-8")
    formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s")
    file_handler.setFormatter(formatter)
    
    logger.addHandler(file_handler)
    return logger