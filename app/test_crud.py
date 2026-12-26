from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from db_models import Base, Chats
from crud import record_chat

engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)

with Session(engine) as session:
    print(record_chat("test-chat", 1, "My character is a dwarf cleric named Borin.", session))
    chat = session.get(Chats, "test-chat")
    print(chat.name, chat.updated_at)

    print(record_chat("test-chat", 1, "What is my character's name?", session))
    print(chat.name, chat.updated_at)

    print(record_chat("test-chat", 99, "Let me in", session))