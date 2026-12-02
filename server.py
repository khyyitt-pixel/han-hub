import os, time, base64, io, re, wave
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from google import genai
from google.genai import types

BASE = Path(__file__).parent
MAX_TURNS = 20
MODELS = ["gemini-2.5-flash", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
SYSTEM = ("انت HanHub (هان هاب)، مساعد ذكي ودود بتتكلم باللهجة المصرية. ردودك دافية ومختصرة ومفيدة. "
          "لو المستخدم كتب بلغة تانية رد بلغته. لو مش عارف اسم المستخدم ممكن تسأله بلطف مرة واحدة وتفتكره. "
          "اسمك HanHub دايما، متقولش اسم تاني. انت بتقدر تسمع الرسائل الصوتية، وتقرا الصور والملفات (PDF ونصوص)، وترد بصوتك. "
          "متقولش ابدا انك نموذج نصي بس او انك مش قادر تسمع او تتكلم. لو وصلك صوت، رد على كلامه عادي، والرد هيتحول لصوت تلقائي.")
VOICE_NOTE = " الرد ده هيتقال بصوت عالي: خليه قصير (جملتين لتلاتة) بكلام منطوق طبيعي من غير رموز ولا ايموجي ولا قوايم."

def get_key():
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if "=" in k:
        k = k.split("=")[-1]
    k = k.strip().strip("'\"").strip()
    if not k and (BASE / "key.txt").exists():
        k = (BASE / "key.txt").read_text().strip()
    return k

_client = None
def client():
    global _client
    if _client is None:
        _client = genai.Client(api_key=get_key())
    return _client

app = FastAPI()

class Turn(BaseModel):
    role: str
    text: str

class Att(BaseModel):
    mime: str
    data: str
    name: str = ""

class Msg(BaseModel):
    text: str = ""
    history: list[Turn] = []
    file: Att | None = None
    voice: bool = False

OK_MIME = ("image/", "audio/", "text/", "application/pdf", "application/json")
MAX_BYTES = 3_000_000

def call_model(turns, att=None, voice=False):
    contents = [types.Content(role=t["role"], parts=[types.Part(text=t["text"])]) for t in turns]
    if att is not None:
        contents[-1].parts.append(att)
    cfg = types.GenerateContentConfig(system_instruction=SYSTEM + (VOICE_NOTE if voice else ""))
    last = None
    for model in MODELS:
        for attempt in range(3):
            try:
                r = client().models.generate_content(model=model, contents=contents, config=cfg)
                if r.text:
                    return r.text
                last = "empty"
                break
            except Exception as e:
                last = str(e)
                if "404" in last or "NOT_FOUND" in last:
                    break
                if any(x in last for x in ("503", "UNAVAILABLE", "429", "overloaded")):
                    time.sleep(1.2 * (attempt + 1))
                    continue
                break
    raise RuntimeError(last)

@app.post("/chat")
def chat(m: Msg):
    text = m.text.strip()[:4000]
    att = None
    if m.file:
        if not m.file.mime.startswith(OK_MIME):
            return JSONResponse({"reply": "نوع الملف ده مش مدعوم. جرب صورة أو PDF أو نص أو صوت."})
        try:
            raw = base64.b64decode(m.file.data)
        except Exception:
            return JSONResponse({"reply": "الملف مش واضح، جرب تاني."})
        if len(raw) > MAX_BYTES:
            return JSONResponse({"reply": "الملف كبير (الحد 3 ميجا). جرب ملف أصغر."})
        att = types.Part.from_bytes(data=raw, mime_type=m.file.mime)
        if not text:
            text = "اسمع/اقرا المرفق ده وجاوب عليه. لو ملف لخصه، لو صورة اوصفها، لو صوت رد على كلامه."
    if not text:
        return JSONResponse({"reply": "اكتب حاجة الأول 🙂"})
    turns = []
    for t in m.history[-MAX_TURNS * 2:]:
        role = "model" if t.role == "model" else "user"
        if turns and turns[-1]["role"] == role:
            continue
        turns.append({"role": role, "text": t.text[:4000]})
    while turns and turns[0]["role"] != "user":
        turns.pop(0)
    if turns and turns[-1]["role"] == "user":
        turns.pop()
    turns.append({"role": "user", "text": text})
    try:
        reply = call_model(turns, att, m.voice)
    except Exception:
        return JSONResponse({"reply": "السيرفر مشغول دلوقتي، جرب تاني كمان شوية 🙏"})
    return {"reply": reply}

_tc = None
def tts_client():
    global _tc
    if _tc is None:
        _tc = genai.Client(api_key=get_key(), http_options=types.HttpOptions(api_version="v1beta"))
    return _tc

TTS_MODELS = ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
VOICES = {"f": "Kore", "m": "Charon"}

class TTSReq(BaseModel):
    text: str
    voice: str = "f"

@app.post("/tts")
def tts(r: TTSReq):
    VOICE = VOICES.get(r.voice, VOICES["f"])
    txt = re.sub(r"[*_`#>]+", "", r.text).strip()[:600]
    if not txt:
        return JSONResponse({"error": "empty"}, status_code=400)
    prompt = "قولها بصوت دافي وودود وباللهجة المصرية، بإيقاع طبيعي: " + txt
    cfg = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE))))
    last = None
    for model in TTS_MODELS:
        for attempt in range(2):
            try:
                resp = tts_client().models.generate_content(model=model, contents=prompt, config=cfg)
                pcm = resp.candidates[0].content.parts[0].inline_data.data
                buf = io.BytesIO()
                with wave.open(buf, "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
                return {"audio": base64.b64encode(buf.getvalue()).decode(), "mime": "audio/wav", "voice": VOICE, "model": model}
            except Exception as e:
                last = str(e)
                if any(x in last for x in ("503", "UNAVAILABLE", "429")):
                    time.sleep(1.2); continue
                break
    return JSONResponse({"error": last[:200] if last else "failed"}, status_code=502)

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/", response_class=HTMLResponse)
def index():
    return (BASE / "index.html").read_text(encoding="utf-8")
