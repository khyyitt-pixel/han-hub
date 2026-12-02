import os, json, time, threading, re
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from google import genai
from google.genai import types

BASE = Path(__file__).parent
MAX_TURNS = 20
MODELS = ["gemini-2.5-flash", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite", "gemini-2.0-flash"]

def get_key():
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if "=" in k:
        k = k.split("=")[-1]
    k = k.strip().strip("'\"").strip()
    if not k and (BASE / "key.txt").exists():
        k = (BASE / "key.txt").read_text().strip()
    return k

client = genai.Client(api_key=get_key())
SYSTEM = ("انت HanHub (هان هاب)، مساعد ذكي ودود بتتكلم باللهجة المصرية. ردودك دافية ومختصرة ومفيدة. "
          "لو المستخدم كتب بلغة تانية رد بلغته. لو مش عارف اسم المستخدم ممكن تسأله بلطف مرة واحدة وتفتكره.")
MEM_FILE = Path(os.environ.get("MEMORY_FILE", BASE / "memory.json"))
lock = threading.Lock()
memory = {}
if MEM_FILE.exists():
    try:
        memory = json.loads(MEM_FILE.read_text())
    except Exception:
        memory = {}

def save():
    try:
        MEM_FILE.write_text(json.dumps(memory, ensure_ascii=False))
    except Exception:
        pass

app = FastAPI()

class Msg(BaseModel):
    text: str
    client_id: str = ""

def call_model(history):
    contents = [types.Content(role=h["role"], parts=[types.Part(text=h["text"])]) for h in history]
    cfg = types.GenerateContentConfig(system_instruction=SYSTEM)
    last = None
    for model in MODELS:
        for attempt in range(3):
            try:
                r = client.models.generate_content(model=model, contents=contents, config=cfg)
                if r.text:
                    return r.text
                last = "empty"
                break
            except Exception as e:
                last = str(e)
                s = last
                if "404" in s or "NOT_FOUND" in s:
                    break
                if "503" in s or "UNAVAILABLE" in s or "429" in s or "overloaded" in s.lower():
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
    raise RuntimeError(last)

@app.post("/chat")
def chat(m: Msg):
    cid = re.sub(r"[^a-zA-Z0-9_-]", "", m.client_id)[:64] or "anon"
    text = m.text.strip()[:4000]
    if not text:
        return JSONResponse({"reply": "اكتب حاجة الأول 🙂"})
    with lock:
        hist = list(memory.get(cid, []))
    hist.append({"role": "user", "text": text})
    try:
        reply = call_model(hist)
    except Exception:
        return JSONResponse({"reply": "السيرفر مشغول دلوقتي، جرب تاني كمان شوية 🙏"})
    hist.append({"role": "model", "text": reply})
    hist = hist[-MAX_TURNS * 2:]
    with lock:
        memory[cid] = hist
        if len(memory) > 2000:
            memory.pop(next(iter(memory)))
        save()
    return {"reply": reply}

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/", response_class=HTMLResponse)
def index():
    return (BASE / "index.html").read_text(encoding="utf-8")
