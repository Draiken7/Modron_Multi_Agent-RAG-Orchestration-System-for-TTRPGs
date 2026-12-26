import asyncio
from chat_store import save_message, chats, client

async def main():
    # Example usage of save_messages function
    # await save_message(
    #     chat_id="chat123",
    #     user_id=1,
    #     message_id="msg001",
    #     role="user",
    #     text="Hello, this is a test message."
    # )
    
    await save_message("test-chat", 1, "m1", "user", "My character is Borin")
    await save_message("test-chat", 1, "m2", "assistant", "Well met, Borin!")
    print(await chats.find_one({"_id": "test-chat"}))
    await client.close()  # Close the MongoDB client connection after the test

if __name__ == "__main__":
    asyncio.run(main())