# HanHub

A small Egyptian-Arabic AI chat assistant (FastAPI + Gemini). Chat history is kept in each visitor's own browser (localStorage) and sent with every message, so visitors never see each other's chats and the server stores nothing.

## Run locally
    pip install -r requirements.txt
    export GEMINI_API_KEY=your_key   # or put it in key.txt (never commit it)
    uvicorn server:app --port 8000

## Deploy
Set the `GEMINI_API_KEY` environment variable on the host. Never commit keys.
