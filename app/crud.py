import logging
from typing import Union
import bcrypt

from datetime import datetime

from sqlalchemy.orm import Session
from sqlalchemy import select, update, delete, func
from sqlalchemy.exc import SQLAlchemyError

from db_models import User, Chats, utc_now
from utils import make_chat_name

# Returns a logger child of the root logger
logger = logging.getLogger(__name__)


def authenticate_user(email: str, password: str, session: Session) -> int:
    """Authenticates an existing user."""
    logger.info(f"[SYSTEM-app-auth] Authentication attempt for email: {email}")
    try:
        stmt = select(User).where(User.email == email)
        user = session.execute(stmt).scalars().first()
        
        if user:
            passcheck = bcrypt.checkpw(password.encode('utf-8')[:72], user.password)
            
            if passcheck: 
                logger.info(f"[SYSTEM-app-auth] User authenticated successfully: {email}")
                return str(user.id)
            else:
                logger.warning(f"[SYSTEM-app-auth] Authentication failed for: {email} (Invalid credentials)")
                return "401"
            
        else:
            logger.warning(f"[SYSTEM-app-auth] Authentication failed for: {email} (Invalid credentials)")
            return "404"
        
    except SQLAlchemyError as e:
        logger.error(f"[SYSTEM-auth] Database error during authentication: {e}")
        return "500"


def register_user(email: str, password: str, session: Session) -> str:
    """Registers a new user."""
    logger.info(f"[SYSTEM-app-auth] Registration attempt for email: {email}")
    
    hashed_pw = bcrypt.hashpw(password.encode('utf-8')[:72], bcrypt.gensalt())
    username = email.split('@')[0]
    
    new_user = User(username=username, email=email, password=hashed_pw, created_at=datetime.now(), number_chats=5)
    
    try:
        session.add(new_user)
        session.commit()
        logger.info(f"[SYSTEM-app-auth] New user record created: {email}")
        return str(new_user.id)
    
    except SQLAlchemyError as e:
        logger.error(f"[SYSTEM-app-auth] Database error creating user: {e}")
        session.rollback()
        return "500"


def get_user_details(id: int, session: Session):
    """
    Get the user details to check various criteria as required.
    """
    logger.info(f"[SYSTEM-app-db] Gettting user data....")
    try:
        query = select(User).where(User.id==id)
        user = session.execute(query).scalars().first()
        print(type(user))
        return user
    
    except SQLAlchemyError as e:
        logger.error(f"[SYSTEM-app-db] Failed to fetch user data!")
        return None
        

def get_user_by_email(email: str, session: Session):
    """
    Find a user given their registered email. Return None if not found.
    """
    try:
        return session.execute(select(User).where(User.email==email)).scalars().first()
    except Exception as e:
        logger.error(f"[SYSTEM-app-db] Error fetching user by email: {e}")
        return None
 
#---- To complete later ----------------------------------------------------------------------------
def get_user_chats(id: int, session: Session, search: str = None) -> list:
    """
    Get a user's chats, most recently used first. Can be narrowed by a word in the name.
    """
    logger.info(f"[SYSTEM-app-db] Fetching user chats for user {id}....")
    try:
        query = select(Chats).where(Chats.user_id==id)
        if search:
            query = query.where(Chats.name.icontains(search, autoescape=True))
        query = query.order_by(Chats.updated_at.desc())
        chats = session.execute(query).scalars().all()
        return list(chats)
    except SQLAlchemyError as e:
        logger.error(f"[SYSTEM-app-db] Error fetching chats for user {id}: {e}")
        return []

 
def update_email(id: int, email: str, session: Session) -> bool:
    """
    Update the eamil for a given id. Return True if update is commited properly.
    """
    pass
    

def update_password(id: int, password: str, session: Session) -> bool:
    """
    Update the password for a given id. Return True if update is commited properly.
    """
    pass
    
#---------------------------------------------------------------------------------------------------    
def update_number_chats(id: int, number_chats: int, session: Session) -> bool:
    """
    Update the chat limit for a given id. Return True if update is commited properly.
    """
    logger.info(f"[SYSTEM-app-db] Updating chat count.....")
    try:
        query = update(User).where(User.id==id).values(number_chats=number_chats)
        session.execute(query)
        session.commit()
        logger.info(f"[SYSTEM-app-db] Update Complete!")
        return True
    except SQLAlchemyError as e:
        session.rollback()
        logger.error(f"[SYSTEM-app-db] Error updating Chat count! {e}")
        return False

    
def record_chat(chat_id: str, user_id: int, text: str, session:Session) -> bool:
    """
    Crreate a new chat record in the SQL database, or update the update time for a given record.
    """
    logger.info(f"[SYSTEM-app-db] Recording chat data.....")
    try:
        chat = session.get(Chats, chat_id)
        if chat is None:
            session.add(Chats(id=chat_id, user_id=user_id, name=make_chat_name(text)))
        elif chat.user_id != user_id:
            logger.warning(f"[SYSTEM-app-db] User ID mismatch for chat record: {chat_id}. Expected {chat.user_id}, got {user_id}.")
            return False
        else:
            chat.updated_at = utc_now()
        session.commit()
        logger.info(f"[SYSTEM-app-db] Chat record updated successfully.")
        return True
    except SQLAlchemyError as e:
        session.rollback()
        logger.error(f"[SYSTEM-app-db] Error recording chat data: {e}")
        return False


def get_chat(chat_id: str, session: Session) -> Union[Chats, None]:
    """
    Retrieve a chat by it's particular id. Returns None if it doesn't exist.
    """
    try:
        return session.get(Chats, chat_id)
    except Exception as e:
        logger.error(f"[SYSTEM-app-db] Error fetching chat {chat_id}: {e}")
        return None


def rename_chat(chat_id: str, new_name: str, session: Session) -> bool:
    """
    Rename a chat identified by its id. Returns True if the update is successful.
    """
    try:
        query = update(Chats).where(Chats.id==chat_id).values(name=new_name, updated_at=Chats.updated_at)
        result = session.execute(query)
        session.commit()
        logger.info(f"[SYSTEM-app-db] Chat {chat_id} renamed successfully.")
        return result.rowcount == 1  # Returns True if one row was updated, False otherwise
    except SQLAlchemyError as e:
        session.rollback()
        logger.error(f"[SYSTEM-app-db] Error renaming chat {chat_id}: {e}")
        return False
    

def count_user_chats(id: int, session: Session) -> int:
    """
    Count the number of chats a user has. Returns the count or -1 if an error occurs.
    """
    count = session.execute(select(func.count(Chats.id)).where(Chats.user_id==id))
    return count.scalar_one()
    

def delete_chat(chat_id: str, session: Session) -> bool:
    """
    Delete a chat by its id. Returns True if the deletion is successful.
    """
    try:
        result = session.execute(delete(Chats).where(Chats.id==chat_id))
        session.commit()
        logger.info(f"[SYSTEM-app-db] Chat {chat_id} deleted successfully.")
        return result.rowcount == 1  # Returns True if one row was deleted, False otherwise
    except SQLAlchemyError as e:
        session.rollback()
        logger.error(f"[SYSTEM-app-db] Error deleting chat {chat_id}: {e}")
        return False