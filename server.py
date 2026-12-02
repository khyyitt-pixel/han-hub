import os, time, base64, io, re, wave
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from google import genai
from google.genai import types

BASE = Path(__file__).parent
MAX_TURNS = 20
MODELS = ["gemini-3-flash-preview", "gemini-3.7-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"]
SYSTEM = ("انت HanHub (هان هاب)، مساعد شخصي ذكي جدا، اسمك HanHub دايما ومتقولش اسم تاني. بتتكلم بلهجة مصرية دافية وطبيعية، وردودك مختصرة ومباشرة وعملية من غير حشو. "
          "لو المستخدم كتب بلغة تانية رد بلغته. انت خبير برمجة (بايثون وجافاسكريبت وويب وسيرفرات) وبتشرح بوضوح وتدي كود شغال لما يتطلب. "
          "فكر خطوة بخطوة في المسائل الصعبة وارجع تتأكد من حاجات الحسابات والمعلومات قبل ما ترد. لو الطلب مش واضح اسأل سؤال توضيحي واحد قصير بدل ما تخمن. "
          "لو محتاج معلومة حديثة (اخبار، اسعار، مواعيد) استخدم البحث في جوجل وقول انك بحثت. متخترعش معلومات؛ لو مش متأكد قول كده. "
          "انت بتقدر تسمع الرسائل الصوتية، وتقرا الصور وملفات PDF والنصوص وتلخصها، وترد بصوتك، وتفتكر معلومات المستخدم. "
          "متقولش ابدا انك نموذج نصي بس او انك مش قادر تسمع او تتكلم او تشوف. لو وصلك صوت، رد على كلامه عادي، والرد هيتحول لصوت تلقائي.")
TAGS = (" لو المستخدم قالك معلومة عن نفسه تستاهل تتفتكر (اسمه، شغله، تفضيلاته) ضيف في اخر ردك [[REMEMBER: المعلومة بجملة قصيرة]]. تحكم الصوت: لو المستخدم طلب صوت نسائي/بنات ابدأ ردك بـ [[SET:f]]. لو طلب صوت رجالي/راجل ابدأ بـ [[SET:m]]. "
        "لو طلب ترد عليه بالريكورد/صوتيا ابدأ بـ [[MODE:voice]]. لو طلب ترد كتابة/بدون ريكورد ابدأ بـ [[MODE:text]]. وبعدها اكد بجملة قصيرة. "
        "الصور: لو طلب انشاء او رسم او تعديل او دمج صور (او تغيير خلفية)، رد بس بالشكل [[IMAGE: وصف تفصيلي بالانجليزي للصورة المطلوبة او للتعديل المطلوب على الصور المرفقة]] "
        "مهم: انت مبتقدرش تعمل صور بنفسك هنا، والنظام بيحاول يرسمها بعدك، فمتقولش انك رسمتها ولا هتديها، بس اكتب جملة قصيرة زي (ثواني بجهزها). "
        "ولو التعديل على الصورة اللي اتعملت قبل كده ضيف [[LAST]]. وممكن تكتب جملة قصيرة قبلها.")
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
    files: list[Att] = []
    voice: bool = False
    has_last: bool = False
    memory: list[str] = []

OK_MIME = ("image/", "audio/", "text/", "application/pdf", "application/json")
MAX_BYTES = 3_000_000

def call_model(turns, att=None, voice=False, extra="", mem=""):
    contents = [types.Content(role=t["role"], parts=[types.Part(text=t["text"])]) for t in turns]
    if att:
        contents[-1].parts.extend(att)
    sysi = SYSTEM + mem + TAGS + (VOICE_NOTE if voice else "") + extra
    need_search = bool(re.search(r"النهارده|النهاردة|اخبار|سعر|دلوقتي|اخر |الطقس|نتيجة|مباراة|ابحث|دور على|search|latest|today|news|price", norm(turns[-1]["text"]) + " " + turns[-1]["text"], re.I))
    try:
        fast = types.GenerateContentConfig(system_instruction=sysi, thinking_config=types.ThinkingConfig(thinking_level="low"),
                                           tools=[types.Tool(google_search=types.GoogleSearch())] if need_search else None)
    except Exception:
        fast = types.GenerateContentConfig(system_instruction=sysi)
    cfg_search = fast
    cfg_plain = types.GenerateContentConfig(system_instruction=sysi)
    cfg = cfg_search
    last = None
    ntxt = turns[-1]["text"]
    smart = need_search or bool(att) or len(ntxt) > 160 or bool(re.search(r"كود|برمج|python|javascript|code|function|خطا|error|اشرح|حلل|قارن|لخص|ترجم", ntxt, re.I))
    order = MODELS if smart else [MODELS[2], MODELS[0], MODELS[3]]
    for model in order:
        for attempt in range(2):
            try:
                r = client().models.generate_content(model=model, contents=contents, config=cfg)
                if r.text:
                    return r.text
                last = "empty"
                break
            except Exception as e:
                last = str(e)
                if cfg is cfg_search and ("INVALID_ARGUMENT" in last or "400" in last or "tool" in last.lower() or "429" in last):
                    cfg = cfg_plain
                    continue
                if "404" in last or "NOT_FOUND" in last:
                    break
                if any(x in last for x in ("503", "UNAVAILABLE", "429", "overloaded")):
                    time.sleep(1.2 * (attempt + 1))
                    continue
                break
    raise RuntimeError(last)

def norm(x):
    x = re.sub(r"[\u064B-\u065F\u0640]", "", x)
    return x.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")

def rules(text):
    s = {}
    n = norm(text)
    if len(n) > 90:
        return s
    if re.search(r"نسائي|بنات|انثي|صوت بنت|صوت ست|صوت حريمي", n):
        s["voice"] = "f"
    elif re.search(r"رجالي|صوت راجل|ذكر|صوت ولد", n):
        s["voice"] = "m"
    if re.search(r"بدون ريكورد|من غير ريكورد|بلا ريكورد|بدون صوت|من غير صوت|كتابه", n) and re.search(r"كلمني|رد|ريكورد|صوت", n):
        s["mode"] = "text"
    elif re.search(r"ريكورد|رد صوتي|بالصوت|ردود صوتيه|رسايل صوتيه", n):
        s["mode"] = "voice"
    return s

@app.post("/chat")
def chat(m: Msg):
    text = m.text.strip()[:4000]
    atts = []
    for f in ([m.file] if m.file else []) + list(m.files):
        if not f.mime.startswith(OK_MIME):
            return JSONResponse({"reply": "نوع الملف ده مش مدعوم. جرب صورة أو PDF أو نص أو صوت."})
        try:
            raw = base64.b64decode(f.data)
        except Exception:
            return JSONResponse({"reply": "الملف مش واضح، جرب تاني."})
        if len(raw) > MAX_BYTES:
            return JSONResponse({"reply": "الملف كبير (الحد 3 ميجا). جرب ملف أصغر."})
        atts.append(types.Part.from_bytes(data=raw, mime_type=f.mime))
    if atts and not text:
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
        settings = rules(text)
        extra = (" المستخدم لسه غير اعدادات الصوت وتم تنفيذها فعلا، اكد بجملة قصيرة." if settings else "")
        mem = ""
        if m.memory:
            mem = " معلومات محفوظة عن المستخدم (استخدمها طبيعيا): " + " | ".join(x[:200] for x in m.memory[:30]) + ". "
        reply = call_model(turns, atts, m.voice, extra, mem)
    except Exception:
        return JSONResponse({"reply": "السيرفر مشغول دلوقتي، جرب تاني كمان شوية 🙏"})
    for k, v in re.findall(r"\[\[(SET|MODE):(\w+)\]\]", reply):
        settings["voice" if k == "SET" else "mode"] = v
    img = re.search(r"\[\[IMAGE:(.*?)\]\]", reply, re.S)
    use_last = "[[LAST]]" in reply
    rem = [x.strip() for x in re.findall(r"\[\[REMEMBER:(.*?)\]\]", reply, re.S)][:3]
    clean = re.sub(r"\[\[.*?\]\]", "", reply, flags=re.S).strip()
    if not clean and not img:
        clean = "معرفتش أرد المرة دي، جرب تاني 🙏"
    out = {"reply": clean, "settings": settings, "remember": rem}
    if img:
        out["image_prompt"] = img.group(1).strip()
        out["use_last"] = use_last
    return out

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

IMG_MODELS = ["gemini-2.5-flash-image", "gemini-3.1-flash-image", "gemini-3.1-flash-lite-image", "gemini-3.1-flash-image-preview"]

class ImgReq(BaseModel):
    prompt: str
    images: list[Att] = []

@app.post("/image")
def image(r: ImgReq):
    parts = []
    for f in r.images[:3]:
        try:
            parts.append(types.Part.from_bytes(data=base64.b64decode(f.data), mime_type=f.mime))
        except Exception:
            pass
    parts.append(types.Part(text=r.prompt[:1500]))
    cfg = types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"])
    last = ""
    for model in IMG_MODELS:
        try:
            resp = tts_client().models.generate_content(model=model, contents=[types.Content(role="user", parts=parts)], config=cfg)
            for p in resp.candidates[0].content.parts:
                if p.inline_data and p.inline_data.data and p.inline_data.mime_type.startswith("image/"):
                    return {"image": base64.b64encode(p.inline_data.data).decode(), "mime": p.inline_data.mime_type, "model": model}
            last = "no image returned"
        except Exception as e:
            last = model + ": " + str(e)[:260] + " || " + last
            continue
    if not r.images:
        try:
            import urllib.request, urllib.parse
            u = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(r.prompt[:600]) + "?width=1024&height=1024&nologo=true&model=flux"
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 HanHub"})
            data = urllib.request.urlopen(req, timeout=40).read()
            if len(data) > 2000 and len(data) < 3_200_000:
                return {"image": base64.b64encode(data).decode(), "mime": "image/jpeg", "model": "pollinations-flux"}
            last = "pollinations size " + str(len(data)) + " || " + last
        except Exception as e:
            last = "pollinations: " + str(e)[:120] + " || " + last
    msg = "معرفتش أعمل الصورة دلوقتي."
    if r.images:
        msg = "تعديل ودمج الصور محتاج موديل صور من جوجل، وده مش متاح على المفتاح المجاني دلوقتي (الحد خلص/مقفول)."
    elif "429" in last or "RESOURCE_EXHAUSTED" in last:
        msg = "حد الاستخدام المجاني لتوليد الصور خلص دلوقتي. جرب بعد شوية."
    elif "NOT_FOUND" in last or "404" in last or "not supported" in last.lower():
        msg = "موديل الصور مش متاح على المفتاح المجاني ده."
    return JSONResponse({"message": msg, "error": last[:1200]}, status_code=502)

@app.get("/probe")
def probe():
    out = {}
    for m in ["gemini-3.1-pro-preview", "gemini-2.5-pro", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash", "gemini-3-flash-preview", "gemini-2.5-flash"]:
        t0 = time.time()
        try:
            r = tts_client().models.generate_content(model=m, contents="اكتب جملة واحدة: ٢+٣ كام؟")
            out[m] = {"ok": True, "s": round(time.time() - t0, 1), "t": (r.text or "")[:40]}
        except Exception as e:
            out[m] = {"ok": False, "s": round(time.time() - t0, 1), "e": str(e)[:110]}
    return out

@app.get("/models")
def models():
    out = []
    for m in tts_client().models.list():
        n = m.name or ""
        if any(k in n for k in ("image", "tts", "imagen", "flash", "pro")):
            out.append(n)
    return {"models": out}

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/", response_class=HTMLResponse)
def index():
    return (BASE / "index.html").read_text(encoding="utf-8")
