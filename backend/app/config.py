"""All settings. The secret values come from backend/.env (copy .env.example to .env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# >>> Put your MongoDB URL in backend/.env as MONGODB_URI <<<
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "placeready")

# >>> Put your Groq API key in backend/.env as GROQ_API_KEY <<<
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

JWT_SECRET = os.getenv("JWT_SECRET", "change-this-secret")
JWT_EXPIRE_HOURS = 12

QUESTIONS_PER_TEST = 20   # every test has 20 questions = 20 marks
ROADMAP_DAYS = 15         # length of the preparation roadmap
