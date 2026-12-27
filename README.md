# UniRAG

A tutor for any university course. Upload your notes and it answers from them,
makes quizzes from them, marks your working, and brings back what you got wrong.
Maths and statistics go through a real calculator.

## What it does

- **Ask:** an agent searches your notes, calculates, or checks Wikipedia, then answers with sources
- **Mark my working:** photograph a handwritten solution and it finds the first line that goes wrong
- **Ready-made practice:** 48 questions in statistics and insurance, where every wrong option is linked to the mistake behind it
- **Quiz from your notes:** writes questions for any course. Each must quote the notes, then survive a second pass where the AI sits the quiz blind
- **Teach:** you explain a topic to a confused classmate, then see what you left out or got wrong
- **Mistakes:** wrong answers come back after 1, 3, 7 and 16 days
- **Exams:** a daily plan up to your exam date that favours your weak topics
- **Results:** how well it works, including what hasn't been measured
- **WhatsApp:** the practice quiz as a WhatsApp chat (needs a Meta business account)

## How an answer is made

```
question → Gemini picks a tool → the tool runs → Gemini reads the result
         → searches again, calculates, or answers with sources
```

| File | Job |
|---|---|
| `app.py` | Web server and API (FastAPI) |
| `agent.py` | The loop above. Removes citations to sources that were never retrieved |
| `solver.py` | Safe calculator: SciPy and SymPy behind a strict allow-list, in a separate process |
| `retrieval.py` | Exact-word search (BM25) and meaning search (Gemini embeddings), joined by rank |
| `extract.py` | Reads PDF, Word, Markdown and text files |
| `quiz.py` | Writes questions from notes and throws away any that fail the quote check or the blind check |
| `teach.py` | The confused classmate, and the feedback |
| `whatsapp.py` | The WhatsApp quiz |
| `public/` | The pages: plain HTML, CSS and JavaScript, no build step |
| `benchmark/` | The questions and measured results |
| `evals/` | The code that measures them |

**Privacy:** uploaded notes, chats, made quizzes, mistakes and exam dates stay in the student's
browser. The server reads an upload and hands it back without keeping it. Notes
are sent to the Gemini API to be indexed, and passages and photos are sent when a
question needs them. On Gemini's free tier, Google may use that data to improve
its products.

## Run it on your computer

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
export GEMINI_API_KEY="your-key"
uvicorn app:app --reload
```

Open http://localhost:8000. Without a key, everything except Ask still works.
Shared course files go in `data/<COURSE_CODE>/`.

## Settings

| Variable | Needed for |
|---|---|
| `GEMINI_API_KEY` | Ask, and search by meaning |
| `GEMINI_MODEL` | Optional. The first model to try. Backups are in `config.py` |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` | WhatsApp. The webhook address is `/api/whatsapp` |

## Measure it

```bash
python -m evals.run retrieval          # does search find the right passage?
python -m evals.run answers --limit 5  # quick trial
python -m evals.run answers            # full ablation and calibration
```

`answers` asks every question to four versions: full UniRAG, without the
calculator, without the notes, and Gemini alone. It reports 95% intervals, an
exact McNemar test, expected calibration error and Brier score. It carries on
from where it stopped if you reach a daily limit. Commit `benchmark/results.json`
to show the numbers on the Results page.

**Limits of the benchmark:** it is small, the questions were drafted with AI, and
no lecturer has reviewed them. Numeric answers are recomputed by the tests. The
search questions were written with the notes open, which makes them easier than
real ones.

## Tests

```bash
pytest
node --test tests_js/*.mjs
```

These use a stand-in for Gemini. They check the code, not the quality of answers.
