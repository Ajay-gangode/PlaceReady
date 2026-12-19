"""Runs one test and connects the five agents. One test = one document in the `sessions` collection."""
import asyncio
import re
import uuid

from fastapi import HTTPException

from .agents import LEVELS, DifficultyTracker, Evaluator, QuestionGenerator
from .config import QUESTIONS_PER_TEST
from .db import db
from .llm import LLMError
from .reporting import build_report, make_pdf
from .topics import TOPICS
from .util import iso, now


async def _load(sid: str, user: dict) -> dict:
    s = await db.sessions.find_one({"_id": sid})
    if not s or s["user_id"] != str(user["_id"]):      # a student can only open their own tests
        raise HTTPException(404, "Test not found")
    return s


def _open_question(s: dict) -> dict | None:
    q = s["questions"][-1] if s["questions"] else None
    return q if q and "score_fraction" not in q else None


def _answered(s: dict) -> int:
    return sum(1 for q in s["questions"] if "score_fraction" in q)


def _public_question(q: dict) -> dict:
    """Only what the student may see BEFORE answering (never the answer key)."""
    return {"number": q["index"] + 1, "concept": q["concept"], "level": q["level"], "qtype": q["qtype"],
            "question": q["question"], "code": q.get("code", ""), "options": q.get("options")}


def _state(s: dict) -> dict:
    cur = _open_question(s)
    return {"id": s["_id"], "title": s["title"], "topic_name": s["topic_name"], "qtype": s["qtype"],
            "total": s["total_questions"], "answered": _answered(s), "status": s["status"],
            "current": _public_question(cur) if cur and s["status"] == "in_progress" else None}


async def _asked_before(user_id: str, topic: str, s: dict) -> list[tuple[str, str]]:
    """Questions of this test + the student's last 3 tests on this topic, so the AI can avoid repeats."""
    asked = [(q["concept"], q["question"]) for q in reversed(s["questions"])]       # newest first
    rows = await db.sessions.find({"user_id": user_id, "topic": topic, "_id": {"$ne": s["_id"]}}) \
        .sort("created_at", -1).limit(3).to_list(3)
    for r in rows:
        asked += [(q["concept"], q["question"]) for q in reversed(r["questions"])]
    return asked


async def _ensure_question(s: dict, user: dict) -> dict:
    """Writes the next question if the test has none open."""
    if s["status"] != "in_progress" or _open_question(s) or len(s["questions"]) >= s["total_questions"]:
        return s
    level = LEVELS[s["level"]]
    recent = [q["concept"] for q in s["questions"]]
    concept = DifficultyTracker.pick_concept(s["stats"], TOPICS[s["topic"]]["concepts"], level, recent)
    asked = await _asked_before(str(user["_id"]), s["topic"], s)
    try:
        data = await QuestionGenerator.generate(s["topic"], concept, level, s["qtype"], asked)
    except LLMError as exc:
        raise HTTPException(503, f"The AI question writer is not available right now ({exc}). Please try again.")
    s["questions"].append({"index": len(s["questions"]), "concept": concept, "level": level,
                           "qtype": s["qtype"], **data})
    await db.sessions.update_one({"_id": s["_id"]}, {"$set": {"questions": s["questions"]}})
    return s


# ------------------------------------------------------------------- public --
async def start_test(user: dict, topic: str, qtype: str) -> dict:
    if topic not in TOPICS:
        raise HTTPException(400, "Unknown topic")
    uid = str(user["_id"])
    if await db.sessions.find_one({"user_id": uid, "v": 2, "status": "in_progress"}):
        raise HTTPException(409, "You have an unfinished test. Resume it or discard it first.")
    kind = "MCQ" if qtype == "mcq" else "Descriptive"
    s = {"_id": uuid.uuid4().hex, "v": 2, "user_id": uid, "user_name": user.get("name", ""),
         "topic": topic, "topic_name": TOPICS[topic]["name"], "qtype": qtype,
         "title": f"{TOPICS[topic]['name']} - {kind}", "total_questions": QUESTIONS_PER_TEST,
         "level": DifficultyTracker.START_LEVEL, "recent": [], "stats": {}, "questions": [],
         "status": "in_progress", "created_at": now(), "completed_at": None, "report": None, "result": None}
    await db.sessions.insert_one(s)
    try:
        s = await _ensure_question(s, user)
    except Exception:
        await db.sessions.delete_one({"_id": s["_id"]})     # do not leave an empty test behind
        raise
    return _state(s)


async def get_state(sid: str, user: dict) -> dict:
    s = await _ensure_question(await _load(sid, user), user)
    return _state(s)


async def submit_answer(sid: str, user: dict, answer: str, selected_index: int | None) -> dict:
    s = await _load(sid, user)
    q = _open_question(s)
    if s["status"] != "in_progress" or not q:
        raise HTTPException(409, "There is no open question")
    if q["qtype"] == "mcq":
        if selected_index is None:
            raise HTTPException(400, "Choose an option first")
        ev = Evaluator.mcq(q, selected_index)
    else:
        if not answer.strip():
            raise HTTPException(400, "Write your answer first")
        try:
            ev = await Evaluator.descriptive(q, answer)
        except LLMError:
            raise HTTPException(503, "The AI examiner is busy. Your answer was not lost - press Submit again.")

    q.update({"answer": answer[:3000], "selected_index": selected_index, "correct": ev["correct"],
              "score_fraction": ev["fraction"], "feedback": ev["feedback"], "covered": ev["covered"],
              "missing": ev["missing"], "score_out_of_10": ev.get("score_out_of_10"), "answered_at": now()})
    DifficultyTracker.record(s["stats"], q["concept"], ev["fraction"])          # agent 3: remember the concept
    s["recent"].append(ev["fraction"])
    s["level"] = DifficultyTracker.next_level(s["level"], s["recent"])          # agent 3: adjust the level
    await db.sessions.update_one({"_id": sid}, {"$set": {
        "questions": s["questions"], "stats": s["stats"], "level": s["level"], "recent": s["recent"]}})

    result = {"correct": q["correct"], "marks": q["score_fraction"], "feedback": q["feedback"],
              "covered": q["covered"], "missing": q["missing"], "score_out_of_10": q["score_out_of_10"]}
    if q["qtype"] == "mcq":
        result.update(selected_index=selected_index, correct_index=q["correct_index"])
    else:
        result["model_answer"] = q["model_answer"]
    answered = _answered(s)
    return {"evaluation": result, "answered": answered, "total": s["total_questions"],
            "is_last": answered >= s["total_questions"], "next_level": LEVELS[s["level"]]}


async def finish(sid: str, user: dict) -> dict:
    s = await _load(sid, user)
    if s["status"] == "completed":
        return {"id": sid}
    if _answered(s) < s["total_questions"]:
        raise HTTPException(400, "Answer all the questions first")
    report = await build_report(s)                                               # agents 4 and 5
    result = {"percent": report["percent"], "marks": report["marks"], "label": report["label"]}
    await db.sessions.update_one({"_id": sid}, {"$set": {
        "status": "completed", "completed_at": now(), "report": report, "result": result}})
    return {"id": sid}


async def discard(sid: str, user: dict) -> dict:
    s = await _load(sid, user)
    if s["status"] != "in_progress":
        raise HTTPException(409, "Only unfinished tests can be discarded")
    await db.sessions.delete_one({"_id": sid})
    return {"ok": True}


async def history(user: dict) -> list[dict]:
    rows = await db.sessions.find({"user_id": str(user["_id"]), "v": 2}, {"questions": 0, "report": 0, "stats": 0}) \
        .sort("created_at", -1).limit(200).to_list(200)
    return [{"id": r["_id"], "title": r["title"], "topic": r["topic"], "qtype": r["qtype"], "status": r["status"],
             "total": r["total_questions"], "created_at": iso(r["created_at"]),
             "percent": (r.get("result") or {}).get("percent"), "label": (r.get("result") or {}).get("label")}
            for r in rows]


def _review(s: dict) -> list[dict]:
    return [{"number": q["index"] + 1, "concept": q["concept"], "level": q["level"], "qtype": q["qtype"],
             "question": q["question"], "code": q.get("code", ""), "options": q.get("options"),
             "correct_index": q.get("correct_index"), "selected_index": q.get("selected_index"),
             "answer": q.get("answer", ""), "model_answer": q.get("model_answer"),
             "marks": q["score_fraction"], "feedback": q.get("feedback", "")}
            for q in s["questions"] if "score_fraction" in q]


async def get_report(sid: str, user: dict) -> dict:
    s = await _load(sid, user)
    if s["status"] != "completed":
        raise HTTPException(409, "This test is not finished yet")
    return {"id": sid, "title": s["title"], "date": iso(s["completed_at"]), "report": s["report"], "review": _review(s)}


async def get_pdf(sid: str, user: dict) -> tuple[bytes, str]:
    s = await _load(sid, user)
    if s["status"] != "completed":
        raise HTTPException(409, "This test is not finished yet")
    data = await asyncio.to_thread(make_pdf, s["report"], s, s.get("user_name", "Student"))
    name = re.sub(r"[^A-Za-z0-9]+", "-", s["title"]).strip("-") or "report"
    return data, f"PlaceReady-{name}.pdf"
