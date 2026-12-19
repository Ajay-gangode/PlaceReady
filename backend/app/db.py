import certifi
from motor.motor_asyncio import AsyncIOMotorClient

from .config import DB_NAME, MONGODB_URI

kwargs = {}
if "mongodb+srv" in MONGODB_URI or "mongodb.net" in MONGODB_URI:
    kwargs["tlsCAFile"] = certifi.where()   # Atlas needs TLS; certifi gives a CA list that works on every OS

client = AsyncIOMotorClient(MONGODB_URI, serverSelectionTimeoutMS=8000, **kwargs)
db = client[DB_NAME]   # two collections: db.users and db.sessions (one document per test)


async def init_indexes() -> None:
    await db.users.create_index("email", unique=True)
    await db.sessions.create_index([("user_id", 1), ("created_at", -1)])
