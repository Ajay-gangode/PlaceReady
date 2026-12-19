# PlaceReady 

Students log in, pick one topic, and take a 20-question test (MCQ or Descriptive). Questions are written fresh by AI,
the difficulty adapts, and at the end they get a score, feedback, a 15-day roadmap and a PDF. Every old test stays in History.

**Stack:** Python FastAPI, MongoDB (Motor), Groq API (free), plain HTML + CSS + JavaScript.

# 1. Where to put your keys  (the only thing you must edit)

Open the folder `backend`, copy `.env.example` to a new file named `.env`, and fill in:

| Line in `backend/.env` | What to put |
|---|---|
| `MONGODB_URI=` | Your MongoDB URL. Atlas: Connect -> Drivers -> copy the string, replace `<password>` with your database user's password. Local MongoDB: `mongodb://localhost:27017` |
| `GROQ_API_KEY=` | Your key from https://console.groq.com/keys |
| `JWT_SECRET=` | Any long random text |

`DB_NAME` and `GROQ_MODEL` can stay as they are. Never upload `.env` to GitHub (it is already in `.gitignore`).
Atlas users: under Network Access allow your IP address, or 0.0.0.0/0 when deploying.

## 2. Run it

```
cd backend
python -m venv .venv
.venv\Scripts\activate          (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```
Open http://localhost:8000 . `http://localhost:8000/api/health` shows whether MongoDB and the Groq key are working.

## 3. How it works

| File | Job |
|---|---|
| `backend/app/agents.py` | The 5 agents |
| `backend/app/engine.py` | Runs a test and calls the agents in order |
| `backend/app/topics.py` | The 10 topics and their concepts (basic ones first) |
| `backend/app/llm.py` | The only file that talks to Groq |
| `backend/app/reporting.py` | Report numbers and the PDF |
| `backend/app/security.py`, `routers/auth.py` | Login: bcrypt password hash + JWT token |
| `frontend/` | `index.html`, `style.css`, `app.js` |

The 5 agents: **Question Generator** (AI), **Evaluator** (MCQ checked by code, descriptive by AI),
**Difficulty Tracker** (plain code: moves easy/medium/hard and remembers weak concepts),
**Report Generator** (AI, one test only) and **Roadmap** (AI, 15 days).

Levels: easy = very easy definitions, medium = easy to moderate, hard = medium to a little hard.
Settings you may change: `QUESTIONS_PER_TEST` and `ROADMAP_DAYS` in `backend/app/config.py`.

Database: two collections, `users` and `sessions` (one document per test). It uses the new database name `placeready`,
so the old project's data is not mixed in; register again on first use.

## 4. Tests

```
cd backend
python -m unittest discover -s tests -v
```
12 tests with a fake database and a fake Groq (no internet or key needed).
