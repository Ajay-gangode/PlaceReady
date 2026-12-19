"""Simple login security: bcrypt password hashing + a signed JWT token."""
import asyncio
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from bson import ObjectId
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import JWT_EXPIRE_HOURS, JWT_SECRET
from .db import db

_bearer = HTTPBearer(auto_error=False)


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(lambda: bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode())


async def verify_password(password: str, hashed: str) -> bool:
    try:
        return await asyncio.to_thread(lambda: bcrypt.checkpw(password.encode(), hashed.encode()))
    except ValueError:
        return False


def create_token(user: dict) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    return jwt.encode({"sub": str(user["_id"]), "exp": exp}, JWT_SECRET, algorithm="HS256")


async def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    """Used by every protected endpoint: reads the token and loads the logged-in student."""
    if creds is None:
        raise HTTPException(401, "Please log in")
    try:
        data = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])
        user = await db.users.find_one({"_id": ObjectId(data["sub"])})
    except Exception:
        raise HTTPException(401, "Session expired, please log in again")
    if not user:
        raise HTTPException(401, "Account not found")
    return user
