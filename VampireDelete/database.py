from motor.motor_asyncio import AsyncIOMotorClient
from .config import MONGO_URL

_client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=10000)
_db = _client["vampire_auto_delete"]
users, groups = _db["users"], _db["groups"]
join_requests = _db["join_requests"]
sudo_users = _db["sudo_users"]

async def ensure_indexes():
    await users.create_index("user_id", unique=True)
    await sudo_users.create_index("user_id", unique=True)
    await groups.create_index("chat_id", unique=True)
    await join_requests.create_index([("chat_id", 1), ("user_id", 1)], unique=True)
    await join_requests.create_index([("chat_id", 1), ("status", 1)])

async def save_user(u):
    await users.update_one({"user_id":u.id},{"$set":{"user_id":u.id,"username":u.username,"full_name":u.full_name}},upsert=True)

async def save_group(c):
    await groups.update_one({"chat_id":c.id},{"$set":{"chat_id":c.id,"title":c.title,"type":c.type}},upsert=True)

async def save_join_request(chat, user):
    await join_requests.update_one(
        {"chat_id": chat.id, "user_id": user.id},
        {"$set": {"chat_id": chat.id, "chat_title": chat.title, "user_id": user.id,
                  "first_name": user.first_name, "username": user.username,
                  "status": "pending"}},
        upsert=True,
    )
