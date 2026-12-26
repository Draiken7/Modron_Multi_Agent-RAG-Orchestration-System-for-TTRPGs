from sqlalchemy import Text, Integer, Column, DateTime, Table
from sqlalchemy.orm import DeclarativeBase
# from sqlalchemy.orm import relationship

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