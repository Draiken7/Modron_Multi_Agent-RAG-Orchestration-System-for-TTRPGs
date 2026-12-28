import logging
import sys

from src.env import PersistentVars


def _get_logger(name: str, log_file, show_in_terminal: bool) -> logging.Logger:
    """
    Create a logger that writes to one of Modron's own log files.
    """
    logger = logging.getLogger(f"modron.{name}")
    if logger.handlers:
        return logger  # Already set up, so don't write every line twice

    logger.setLevel(logging.INFO)
    logger.propagate = False  # Keep Modron's lines out of the app's own log
    text_only = logging.Formatter("%(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8", delay=True)
    file_handler.setFormatter(text_only)
    logger.addHandler(file_handler)

    if show_in_terminal:
        terminal_handler = logging.StreamHandler(sys.stdout)
        terminal_handler.setFormatter(text_only)
        logger.addHandler(terminal_handler)

    return logger


def get_graph_logger(name: str, show_in_terminal: bool = False) -> logging.Logger:
    """
    For the agents: writes to graph_log.txt.
    """
    return _get_logger(name, PersistentVars.LOG_FILE, show_in_terminal)


def get_data_logger(name: str) -> logging.Logger:
    """
    For reading rulebooks: writes to data_log.txt and shows progress in the terminal.
    """
    return _get_logger(name, PersistentVars.DATA_LOG_FILES, show_in_terminal=True)
