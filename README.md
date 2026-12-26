# UniRAG

An AI tutor for university courses. It searches your lecture notes, works out
statistics questions with real calculations, and shows where each answer came from.

## How it works

```
question → Gemini picks a tool → the tool runs → Gemini reads the result
         → searches again, calculates, or answers with sources
```

| File | Job |
|---|---|
| `agent.py` | The loop above. Removes citations to sources that were never retrieved |
| `solver.py` | Safe calculator: SciPy and SymPy behind a strict allow-list, in a separate process |
| `retrieval.py` | FAISS (meaning) + BM25 (exact words), then cross-encoder re-ranking |
| `extract.py` | Reads PDF, Word, Markdown and text files and splits them into chunks |
| `app.py` | Streamlit page |

Uploaded files stay in the student's own session. They are not saved to disk or
shown to other users. Passages found by a search are sent to the Gemini API.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY="your-key"
streamlit run app.py
```

To use another model: `export GEMINI_MODEL="gemini-3.5-flash-lite"`

With Docker:

```bash
docker build -t unirag-app .
docker run -p 8501:8501 -e GEMINI_API_KEY="your-key" unirag-app
```

Put shared course files in `data/<COURSE_CODE>/`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use fake models, so they need no API key. They check the code, not how
good the answers are.

## Not done yet

- Answer quality and retrieval accuracy have not been measured
- Scanned PDFs and handwriting are not read
- Mastery tracking and past-question practice
