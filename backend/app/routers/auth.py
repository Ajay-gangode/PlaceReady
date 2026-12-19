import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..db import db
from ..security import create_token, current_user, hash_password, verify_password
from ..util import now

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(max_length=120)
    password: str = Field(min_length=6, max_length=72)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise ValueError("Enter a valid email address")
        return v


class LoginIn(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


def public_user(u: dict) -> dict:
    return {"id": str(u["_id"]), "name": u.get("name"), "email": u.get("email")}


@router.post("/register")
async def register(body: RegisterIn):
    if await db.users.find_one({"email": body.email}):
        raise HTTPException(409, "An account with this email already exists")
    user = {"name": body.name.strip(), "email": body.email,
            "password_hash": await hash_password(body.password), "created_at": now()}
    await db.users.insert_one(user)   # MongoDB adds user["_id"]
    return {"token": create_token(user), "user": public_user(user)}


@router.post("/login")
async def login(body: LoginIn):
    user = await db.users.find_one({"email": body.email})
    if not user or not await verify_password(body.password, user.get("password_hash", "")):
        raise HTTPException(401, "Wrong email or password")
    return {"token": create_token(user), "user": public_user(user)}


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return public_user(user)
