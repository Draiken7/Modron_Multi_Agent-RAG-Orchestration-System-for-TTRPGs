import os
import logging
import google.genai as genai
from typing import Optional
from sqlalchemy import create_engine
from datetime import datetime
from sqlalchemy.orm import Session
from db_models import Base
from dotenv import load_dotenv
from pathlib import Path


logger = logging.getLogger(__name__)

class setupConfigurator:
    """
    Class to handle all setpup configurations for the application, including database setup and api keys for google Studio etc.
    """
    def __init__(self):
        load_dotenv()
        try:
            self.genai_api_key = os.environ.get("GOOGLE_API_KEY", "No API Key Found")
            self.genai_client = genai.Client(api_key=self.genai_api_key)
            logger.info(f"[SYSTEM-app] Google API key loaded at {datetime.now()}\n")
        except Exception as e:
            logger.error(f"[SYSTEM-app] Error loading Google API key at {datetime.now()}: {e}\n")

        try:
            # For cloud, setup a default db or the database URI
            self.default_db = f"sqlite:///{Path(__file__).with_name('db.sqlite3').as_posix()}"
            self.db_engine = create_engine(os.environ.get("DATABASE_URI", self.default_db), echo=True, hide_parameters=True)
            logger.info(f"[SYSTEM-app] Database engine created at {datetime.now()}\n")
        except Exception as e:
            logger.error(f"[SYSTEM-app] Error creating database engine at {datetime.now()}: {e}\n")
        
        
        try: 
            Base.metadata.create_all(self.db_engine)
            logger.info(f"[SYSTEM-app] Create all functions called at {datetime.now()}\n")
        except Exception as e:
            logger.error(f"[SYSTEM-app] Error creating database tables at {datetime.now()}: {e}\n")
            
        try:
            self.session = Session(self.db_engine)
            logger.info(f"[SYSTEM-app] Session created at {datetime.now()}\n")
        except Exception as e:
            logger.error(f"[SYSTEM-app] Error creating session at {datetime.now()}: {e}\n")