from sqlalchemy import Text, Integer, Column, DateTime, Table, ForeignKey
from sqlalchemy.orm import DeclarativeBase
# from sqlalchemy.orm import relationship
from datetime import datetime, timezone

def utc_now():
    return datetime.now(timezone.utc)

class Base(DeclarativeBase):
    """
    Base class for all ORM models.
    """
    pass


class User(Base):
    """
    ORM for the User table in the database.
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(Text, unique=True, index=True)
    email = Column(Text, unique=True, index=True)
    password = Column(Text)
    created_at = Column(DateTime)
    number_chats = Column(Integer, default=0)
    

    
class Chats(Base):
    """
    ORM for the Chats table in the database.
    """
    __tablename__ = "chats"

    id = Column(Text, primary_key=True)  #take this from chainlit
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)  # Foreign key to the User table
    name = Column(Text)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)