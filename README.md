# Nouri chat

A small Egyptian-Arabic AI chat assistant (FastAPI + Gemini). Each visitor gets a private memory keyed by a random id stored in their browser.

## Run locally
    pip install -r requirements.txt
    export GEMINI_API_KEY=your_key   # or put it in key.txt (never commit it)
    uvicorn server:app --port 8000

## Deploy (Render)
Build: `pip install -r requirements.txt`
Start: `uvicorn server:app --host 0.0.0.0 --port $PORT`
Set env var `GEMINI_API_KEY` in the dashboard.
