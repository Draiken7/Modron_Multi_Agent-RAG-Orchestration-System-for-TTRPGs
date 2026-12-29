import logging

import chainlit as cl

from typing import Union
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from settings import settings
from crud import authenticate_user, register_user, get_user_details, update_number_chats, count_user_chats, get_chat


logger = logging.getLogger(__name__)


def login_signup(email: str, password: str, session: Session) -> Union[None, str]:
    """
    Implements the 'magic login' fallback to registration.
    """
    auth_result = authenticate_user(email, password, session)
    
    # Handle User Not Found -> Auto Register
    if auth_result == "404":
        reg_result = register_user(email, password, session)
        
        if reg_result == "500":
            logger.error(f"[SYSTEM-app-auth] Registration failed for email: {email} (Database error)")
            return None 
        
        # Registration successful, return the new user
        return reg_result
        
    # Handle specific Auth Failures
    elif auth_result == "401":
        logger.info(f"[SYSTEM-app-auth] Authentication failed for email: {email} (Invalid credentials)")
        return None
    elif auth_result == "500":
        logger.error(f"[SYSTEM-app-auth] Authentication failed for email: {email} (Database error)")
        return None
        
    # Handle Auth Success
    else:
        return auth_result
    
    
def can_use_chat(id: int, chat_id: str, session: Session) -> bool:
    """
    A saved chat can always be continued. A new one needs a free place.
    """
    # user = get_user_details(id, session)
    # if user:
    #     if user.number_chats > 0:
    #         logger.info(f"[SYSTEM-app-chatManagement] User can create new chat.")
    #         update_status = update_number_chats(id=user.id, number_chats=user.number_chats-1, session=session)
            
    #         if update_status:
    #             logger.info(f"[SYSTEM-app-db] User Chat Limit Updated! New Count: {user.number_chats-1}")
    #             return True
    #         else:
    #             logger.error(f"[SYSTEM-app-db] Failed to update Chat limit.")
    #             return False
        
    #     else:
    #         logger.info(f"[SYSTEM-app-db] User chat limit already reached!")
    #         return False
        
    # else:
    #     logger.error(f"[SYSTEM-app-db] Unable to parse user data!")
    #     return False
    
    try:
        chat = get_chat(chat_id, session)
        if chat is not None:
            return chat.user_id == id
        return count_user_chats(id, session) < settings.max_chats
    except SQLAlchemyError as e:
        logger.error(f"[SYSTEM-app-chatManagement] Could not check the chat limit for user {id}: {e}")
        return False