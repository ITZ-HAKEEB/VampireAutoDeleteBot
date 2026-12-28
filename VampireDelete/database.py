from motor.motor_asyncio import AsyncIOMotorClient
from .config import MONGO_URL
_client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=10000)
_db = _client["vampire_auto_delete"]
users, groups = _db["users"], _db["groups"]
async def ensure_indexes():
    await users.create_index("user_id", unique=True)
    await groups.create_index("chat_id", unique=True)
async def save_user(u):
    await users.update_one({"user_id":u.id},{"$set":{"user_id":u.id,"username":u.username,"full_name":u.full_name}},upsert=True)
async def save_group(c):
    await groups.update_one({"chat_id":c.id},{"$set":{"chat_id":c.id,"title":c.title,"type":c.type}},upsert=True)
