from typing import Literal, Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from .. import engine
from ..security import current_user
from ..topics import TOPICS

router = APIRouter(prefix="/api", tags=["tests"])


class StartIn(BaseModel):
    topic: str
    format: Literal["mcq", "descriptive"]


class AnswerIn(BaseModel):
    answer: str = Field(default="", max_length=4000)
    selected_index: Optional[int] = Field(default=None, ge=0, le=3)


@router.get("/topics")
async def topics(user: dict = Depends(current_user)):
    return [{"id": k, "name": v["name"], "icon": v["icon"], "desc": v["desc"]} for k, v in TOPICS.items()]


@router.post("/tests")
async def start(body: StartIn, user: dict = Depends(current_user)):
    return await engine.start_test(user, body.topic, body.format)


@router.get("/tests/{sid}")
async def state(sid: str, user: dict = Depends(current_user)):
    return await engine.get_state(sid, user)


@router.post("/tests/{sid}/answer")
async def answer(sid: str, body: AnswerIn, user: dict = Depends(current_user)):
    return await engine.submit_answer(sid, user, body.answer, body.selected_index)


@router.post("/tests/{sid}/finish")
async def finish(sid: str, user: dict = Depends(current_user)):
    return await engine.finish(sid, user)


@router.delete("/tests/{sid}")
async def discard(sid: str, user: dict = Depends(current_user)):
    return await engine.discard(sid, user)


@router.get("/tests/{sid}/report")
async def report(sid: str, user: dict = Depends(current_user)):
    return await engine.get_report(sid, user)


@router.get("/tests/{sid}/report.pdf")
async def report_pdf(sid: str, user: dict = Depends(current_user)):
    data, filename = await engine.get_pdf(sid, user)
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/history")
async def history(user: dict = Depends(current_user)):
    return await engine.history(user)
