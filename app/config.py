import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from db_models import Base
from settings import settings

logger = logging.getLogger(__name__)


class setupConfigurator:
    """
    Connects to the SQL database and creates any missing tables.
    """
    def __init__(self):
        try:
            self.db_engine = create_engine(settings.database_uri, hide_parameters=True)
            Base.metadata.create_all(self.db_engine)
            self.session = Session(self.db_engine)
            logger.info("[SYSTEM-app] Database ready.")
        except Exception:
            logger.exception("[SYSTEM-app] Could not set up the database.")
            raise
