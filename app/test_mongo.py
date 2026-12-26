import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

async def test_connection():
    # print("Testing MongoDB connection...\n", os.environ.get("MONGODB_URI"))
    
    # 1. Point the client to your local MongoDB service
    client = AsyncIOMotorClient(os.environ.get("MONGODB_URI"))
    
    try:
        # 2. Send a 'ping' command to the admin database
        await client.admin.command('ping')
        print("✅ Connection successful! MongoDB is listening.")
        
        # 3. List the default databases to prove we can read data
        databases = await client.list_database_names()
        print(f"Available databases: {databases}")
        
    except Exception as e:
        print(f"❌ Connection failed: {e}")

# Run the async function
asyncio.run(test_connection())