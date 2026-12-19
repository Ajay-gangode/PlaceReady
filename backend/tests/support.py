"""Test helpers: an in-memory MongoDB look-alike and a fake Groq.

The tests need no network, no MongoDB and no API key. If a library such as
FastAPI is not installed (for example in a locked-down sandbox) a tiny stand-in
is registered so the engine logic can still be exercised.
"""
import copy
import importlib
import random
import string
import sys
import types
import uuid
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def _missing(name: str) -> bool:
    try:
        importlib.import_module(name)
        return False
    except ImportError:
        return True


def install_stand_ins() -> None:
    if _missing("fastapi"):
        fa = types.ModuleType("fastapi")

        class HTTPException(Exception):
            def __init__(self, status_code, detail=None):
                super().__init__(detail)
                self.status_code, self.detail = status_code, detail

        fa.HTTPException = HTTPException
        fa.Depends = lambda dep=None: dep
        sec = types.ModuleType("fastapi.security")
        sec.HTTPBearer = type("HTTPBearer", (), {"__init__": lambda self, auto_error=True: None})
        sec.HTTPAuthorizationCredentials = type("HTTPAuthorizationCredentials", (), {})
        sys.modules.update({"fastapi": fa, "fastapi.security": sec})
    if _missing("bson"):
        mod = types.ModuleType("bson")
        mod.ObjectId = type("ObjectId", (str,), {})
        sys.modules["bson"] = mod
    if _missing("motor"):
        motor = types.ModuleType("motor")
        ma = types.ModuleType("motor.motor_asyncio")

        class AsyncIOMotorClient:
            def __init__(self, *a, **k):
                pass

            def __getitem__(self, name):
                return SimpleNamespace()

        ma.AsyncIOMotorClient = AsyncIOMotorClient
        sys.modules.update({"motor": motor, "motor.motor_asyncio": ma})
    if _missing("bcrypt"):
        bc = types.ModuleType("bcrypt")
        bc.gensalt = lambda: b""
        bc.hashpw = lambda pw, salt: b"hashed:" + pw
        bc.checkpw = lambda pw, hashed: hashed == b"hashed:" + pw
        sys.modules["bcrypt"] = bc
    if _missing("httpx"):
        hx = types.ModuleType("httpx")
        hx.AsyncClient = type("AsyncClient", (), {})
        hx.Timeout = lambda *a, **k: None
        hx.HTTPError = type("HTTPError", (Exception,), {})
        sys.modules["httpx"] = hx


install_stand_ins()


# ------------------------------------------------------------- fake MongoDB --
def _match(doc: dict, flt: dict) -> bool:
    for key, want in (flt or {}).items():
        have = doc.get(key)
        if isinstance(want, dict) and "$ne" in want:
            if have == want["$ne"]:
                return False
        elif isinstance(want, dict) and "$in" in want:
            if have not in want["$in"]:
                return False
        elif have != want:
            return False
    return True


def _project(doc: dict, proj: dict | None) -> dict:
    doc = copy.deepcopy(doc)
    if proj and all(v == 0 for v in proj.values()):
        for k in proj:
            doc.pop(k, None)
    return doc


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction=1):
        self.docs.sort(key=lambda d: (d.get(key) is None, d.get(key)), reverse=direction == -1)
        return self

    def limit(self, n):
        self.docs = self.docs[:n]
        return self

    async def to_list(self, length=None):
        return self.docs


class _Collection:
    def __init__(self):
        self.docs: list[dict] = []

    async def find_one(self, flt, proj=None):
        for d in self.docs:
            if _match(d, flt):
                return _project(d, proj)
        return None

    def find(self, flt=None, proj=None):
        return _Cursor([_project(d, proj) for d in self.docs if _match(d, flt or {})])

    async def insert_one(self, doc):
        doc.setdefault("_id", uuid.uuid4().hex)
        self.docs.append(copy.deepcopy(doc))
        return SimpleNamespace(inserted_id=doc["_id"])

    async def update_one(self, flt, update):
        for d in self.docs:
            if _match(d, flt):
                d.update(copy.deepcopy(update["$set"]))
                return SimpleNamespace(matched_count=1)
        return SimpleNamespace(matched_count=0)

    async def delete_one(self, flt):
        for i, d in enumerate(self.docs):
            if _match(d, flt):
                del self.docs[i]
                break

    async def count_documents(self, flt):
        return sum(1 for d in self.docs if _match(d, flt))


class FakeDB:
    def __init__(self):
        self.users, self.sessions = _Collection(), _Collection()


# ---------------------------------------------------------------- fake Groq --
def _words(n=8):
    return " ".join("".join(random.choices(string.ascii_lowercase, k=random.randint(4, 9))) for _ in range(n))


class FakeLLM:
    """Stands in for llm.chat_json. Set .fail or .desc_score to simulate situations."""

    def __init__(self):
        self.fail = False
        self.desc_score = 7
        self.prompts: list[str] = []      # every question prompt that was sent
        self.force_text: list[str] = []   # question texts to return first (to simulate repeated questions)
        self.ambiguous = 0                # the next N checker calls say "two options are correct"
        self.checks = 0
        self.right_text = ""

    async def __call__(self, system, user, temperature=0.8, max_tokens=1200):
        from app.llm import LLMError
        if self.fail:
            raise LLMError("simulated outage")
        if "Write ONE multiple-choice question" in user:
            self.prompts.append(user)
            options = [_words(2) for _ in range(4)]
            idx = random.randint(0, 3)
            self.right_text = options[idx]
            text = self.force_text.pop(0) if self.force_text else f"{_words()} ?"
            return {"question": text, "code": "", "options": options, "correct_index": idx,
                    "explanation": "Because.", "why_others_wrong": ["x", "y", "z"]}
        if "Write ONE short descriptive question" in user:
            self.prompts.append(user)
            return {"question": f"Explain {_words()}", "code": "", "model_answer": "A model answer. " * 3,
                    "key_points": ["point one", "point two", "point three"]}
        if "Which options are correct?" in user:
            self.checks += 1
            lines = [l for l in user.splitlines() if l[:3] in ("A. ", "B. ", "C. ", "D. ")]
            right = "ABCD"[[l[3:] for l in lines].index(self.right_text)]
            if self.ambiguous > 0:
                self.ambiguous -= 1
                return {"correct_options": [right, "ABCD"[("ABCD".index(right) + 1) % 4]]}
            return {"correct_options": [right]}
        if "Ideal answer:" in user:
            return {"score": self.desc_score, "covered": ["point one"], "missing": ["point three"],
                    "feedback": "Good start; add the missing point."}
        if '"strengths"' in user:
            return {"summary": "You did well.", "strengths": ["A", "B", "C"], "weaknesses": ["D", "E", "F"],
                    "improvements": ["Do X", "Do Y", "Do Z", "Do W"]}
        if '"days"' in user:
            return {"days": [{"day": i, "focus": "Concept", "tasks": ["Study", "Practice"], "hours": 2}
                             for i in range(1, 16)]}
        return {}
