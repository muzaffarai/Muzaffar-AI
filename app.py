import io
import json
import os
import re
import uuid
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

try:
    from gtts import gTTS
    HAS_GTTS = True
except Exception:
    HAS_GTTS = False

st.set_page_config(page_title="Muzaffar AI", page_icon="✨", layout="wide")

DEFAULT_MODEL = "gemini-3.5-flash-lite"
SYSTEM_PROMPT = (
    "You are Muzaffar AI, a helpful, concise, and accurate assistant. "
    "Reply in the same language the user uses unless asked otherwise."
)
HISTORY_FILE = "muzaffar_chats_history.json"

VOICE_PRESETS = {
    "Auto Default (Most Reliable)": {"hints": [], "gender": "auto", "rate": 1.0, "pitch": 1.0, "gtts_lang": "en"},
    "Female - Aria (Natural)": {"hints": ["aria", "jenny", "michelle", "female"], "gender": "female", "rate": 1.0, "pitch": 1.05, "gtts_lang": "en"},
    "Female - Zira (Clear)": {"hints": ["zira", "samantha", "hazel", "female"], "gender": "female", "rate": 1.0, "pitch": 1.08, "gtts_lang": "en"},
    "Female - Hindi/Urdu (gTTS)": {"hints": ["hi", "ur", "heera", "swara", "female"], "gender": "female", "rate": 0.98, "pitch": 1.05, "gtts_lang": "hi"},
    "Male - Guy (Natural)": {"hints": ["guy", "ryan", "christopher", "male"], "gender": "male", "rate": 1.0, "pitch": 0.96, "gtts_lang": "en"},
    "Male - David (Classic)": {"hints": ["david", "mark", "daniel", "male"], "gender": "male", "rate": 1.0, "pitch": 0.92, "gtts_lang": "en"},
    "Male - Google EN": {"hints": ["google uk english male", "rishi", "male"], "gender": "male", "rate": 0.98, "pitch": 0.95, "gtts_lang": "en"},
}


@st.cache_resource
def get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def get_api_key() -> str:
    if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
        return st.secrets["GEMINI_API_KEY"]
    return ""


def clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"```.*?```", " ", text, flags=re.S)
    cleaned = re.sub(r"[#*_`~>\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:1500]


def create_empty_chat() -> tuple[str, dict]:
    chat_id = str(uuid.uuid4())[:8]
    return chat_id, {"title": "New Chat", "messages": []}


def load_chats_from_disk() -> dict:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and data:
                    return data
        except Exception:
            pass
    first_id, first_chat = create_empty_chat()
    return {first_id: first_chat}


def save_chats_to_disk(chats: dict):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(chats, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def extract_pdf_text(uploaded_file) -> str:
    reader = PdfReader(uploaded_file)
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append(f"--- Page {i} ---\n{txt}")
    return "\n\n".join(pages)


def build_pdf_bytes(title: str, content: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    margin = 50
    y = height - margin

    c.setFont("Helvetica-Bold", 14)
    c.drawString(margin, y, title[:90])
    y -= 28

    c.setFont("Helvetica", 10)
    for raw_line in content.splitlines():
        line = raw_line.encode("latin-1", "replace").decode("latin-1")
        while len(line) > 95:
            chunk, line = line[:95], line[95:]
            if y < margin + 20:
                c.showPage()
                c.setFont("Helvetica", 10)
                y = height - margin
            c.drawString(margin, y, chunk)
            y -= 14

        if y < margin + 20:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = height - margin
        c.drawString(margin, y, line)
        y -= 14

    c.save()
    buf.seek(0)
    return buf.read()


@st.cache_data(show_spinner=False)
def generate_mp3_bytes(text: str, lang: str) -> bytes | None:
    if not HAS_GTTS or not text.strip():
        return None
    try:
        buf = io.BytesIO()
        tts = gTTS(text=text[:1200], lang=lang)
        tts.write_to_fp(buf)
        buf.seek(0)
        return buf.read()
    except Exception:
        return None


def speak_button(text: str, key_suffix: str, voice_label: str):
    preset = VOICE_PRESETS.get(voice_label, VOICE_PRESETS["Auto Default (Most Reliable)"])
    spoken_text = clean_for_speech(text)
    safe_text = json.dumps(spoken_text)
    hints_json = json.dumps(preset["hints"])
    gender_json = json.dumps(preset["gender"])
    rate = float(preset["rate"])
    pitch = float(preset["pitch"])

    html = f"""
    <div style="display:flex;gap:8px;align-items:center;margin-top:4px;flex-wrap:wrap;">
      <button id="play_{key_suffix}" style="padding:4px 10px;border-radius:6px;border:1px solid #555;cursor:pointer;">
        🔊 Listen
      </button>
      <button id="stop_{key_suffix}" style="padding:4px 10px;border-radius:6px;border:1px solid #555;cursor:pointer;">
        ⏹ Stop
      </button>
      <span id="status_{key_suffix}" style="font-size:12px;opacity:0.85;"></span>
    </div>
    <script>
      (function() {{
        const synth = window.speechSynthesis || (window.parent && window.parent.speechSynthesis);
        const playBtn = document.getElementById("play_{key_suffix}");
        const stopBtn = document.getElementById("stop_{key_suffix}");
        const statusEl = document.getElementById("status_{key_suffix}");
        const text = {safe_text};
        const hints = {hints_json};
        const gender = {gender_json};

        if (!synth || !text) {{
          statusEl.textContent = "Use MP3 fallback below";
          return;
        }}

        function pickVoice() {{
          if (gender === "auto") return null;
          const voices = synth.getVoices ? synth.getVoices() : [];
          if (!voices.length) return null;
          for (const h of hints) {{
            const match = voices.find(v => (v.name || "").toLowerCase().includes(h) || (v.lang || "").toLowerCase().includes(h));
            if (match) return match;
          }}
          return null;
        }}

        function speakChunks(chunks, idx, chosen) {{
          if (idx >= chunks.length) {{
            statusEl.textContent = "";
            return;
          }}
          const u = new SpeechSynthesisUtterance(chunks[idx]);
          if (chosen) u.voice = chosen;
          u.rate = {rate};
          u.pitch = {pitch};
          u.onstart = () => {{
            statusEl.textContent = chosen ? "Playing (" + chosen.name + ")" : "Playing (Browser)";
          }};
          u.onerror = () => {{
            statusEl.textContent = "Browser TTS blocked — use MP3 below";
          }};
          u.onend = () => speakChunks(chunks, idx + 1, chosen);
          synth.speak(u);
        }}

        playBtn.onclick = () => {{
          try {{
            synth.cancel();
            const chunks = text.match(/.{{1,220}}(\\s|$)/g) || [text];
            const chosen = pickVoice();
            setTimeout(() => speakChunks(chunks, 0, chosen), 80);
          }} catch (e) {{
            statusEl.textContent = "Use MP3 fallback below";
          }}
        }};

        stopBtn.onclick = () => {{
          try {{ synth.cancel(); }} catch (e) {{}}
          statusEl.textContent = "";
        }};
      }})();
    </script>
    """
    components.html(html, height=44)

    audio_key = f"mp3_on_{key_suffix}"
    if st.session_state.get(audio_key):
        mp3 = generate_mp3_bytes(spoken_text, preset["gtts_lang"])
        if mp3:
            st.audio(mp3, format="audio/mp3")
        else:
            st.caption("MP3 fallback ke liye `gTTS` install karein ya browser TTS check karein.")
    else:
        if st.button("🎵 MP3 Audio", key=f"btn_{audio_key}"):
            st.session_state[audio_key] = True
            st.rerun()


def voice_input_bar(lang_code: str = "ur-PK"):
    safe_lang = json.dumps(lang_code)
    html = f"""
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px;">
      <button id="mic_btn" style="padding:6px 12px;border-radius:8px;border:1px solid #666;cursor:pointer;font-weight:600;">
        🎙️ Speak to Ask
      </button>
      <span id="mic_status" style="font-size:12px;opacity:0.85;">Click mic and speak; text will go to chat box.</span>
    </div>
    <script>
      (function() {{
        const btn = document.getElementById("mic_btn");
        const statusEl = document.getElementById("mic_status");
        const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;

        if (!SpeechRec) {{
          statusEl.textContent = "Mic speech-to-text is not supported in this browser.";
          btn.disabled = true;
          return;
        }}

        const rec = new SpeechRec();
        rec.lang = {safe_lang};
        rec.interimResults = false;
        rec.maxAlternatives = 1;

        function sendToStreamlitInput(transcript) {{
          const doc = window.parent ? window.parent.document : document;
          const inputs = doc.querySelectorAll('textarea[data-testid="stChatInputTextArea"]');
          const inputEl = inputs.length ? inputs[inputs.length - 1] : null;
          if (!inputEl) {{
            statusEl.textContent = "Heard: " + transcript + " (paste manually)";
            return;
          }}
          const nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
          nativeSetter.call(inputEl, transcript);
          inputEl.dispatchEvent(new Event("input", {{ bubbles: true }}));
          inputEl.focus();

          setTimeout(() => {{
            const sendBtn = doc.querySelector('button[data-testid="stChatInputSubmitButton"]');
            if (sendBtn) sendBtn.click();
          }}, 120);
        }}

        btn.onclick = () => {{
          try {{
            statusEl.textContent = "Listening...";
            rec.start();
          }} catch (e) {{
            statusEl.textContent = "Mic already active or blocked.";
          }}
        }};

        rec.onresult = (event) => {{
          const transcript = event.results[0][0].transcript || "";
          statusEl.textContent = "Heard: " + transcript;
          sendToStreamlitInput(transcript);
        }};

        rec.onerror = (event) => {{
          statusEl.textContent = "Mic error: " + (event.error || "permission denied");
        }};

        rec.onend = () => {{
          if (statusEl.textContent === "Listening...") {{
            statusEl.textContent = "Stopped.";
          }}
        }};
      }})();
    </script>
    """
    components.html(html, height=44)


api_key = get_api_key()
if not api_key:
    st.error("Streamlit Secrets mein `GEMINI_API_KEY` set nahi hai.")
    st.stop()

client = get_client(api_key)

if "chats" not in st.session_state or not st.session_state.chats:
    st.session_state.chats = load_chats_from_disk()
if "active_chat_id" not in st.session_state or st.session_state.active_chat_id not in st.session_state.chats:
    st.session_state.active_chat_id = next(iter(st.session_state.chats.keys()))
if "edited_pdf_bytes" not in st.session_state:
    st.session_state.edited_pdf_bytes = None
if "voice_choice" not in st.session_state:
    st.session_state.voice_choice = "Auto Default (Most Reliable)"

active_chat = st.session_state.chats[st.session_state.active_chat_id]

with st.sidebar:
    st.header("💬 Chats")
    if st.button("➕ New Chat", use_container_width=True):
        new_id, new_chat = create_empty_chat()
        st.session_state.chats[new_id] = new_chat
        st.session_state.active_chat_id = new_id
        save_chats_to_disk(st.session_state.chats)
        st.rerun()

    for chat_id in reversed(list(st.session_state.chats.keys())):
        chat_obj = st.session_state.chats[chat_id]
        col_chat, col_menu = st.columns([5, 1])
        with col_chat:
            label = ("▶ " if chat_id == st.session_state.active_chat_id else "📄 ") + chat_obj["title"][:26]
            if st.button(label, key=f"chat_{chat_id}", use_container_width=True):
                st.session_state.active_chat_id = chat_id
                st.rerun()
        with col_menu:
            with st.popover("⋮"):
                if st.button("🧹 Clear", key=f"clear_{chat_id}", use_container_width=True):
                    st.session_state.chats[chat_id]["messages"] = []
                    st.session_state.chats[chat_id]["title"] = "New Chat"
                    save_chats_to_disk(st.session_state.chats)
                    st.rerun()
                if st.button("🗑️ Delete", key=f"del_{chat_id}", use_container_width=True):
                    del st.session_state.chats[chat_id]
                    if not st.session_state.chats:
                        fallback_id, fallback_chat = create_empty_chat()
                        st.session_state.chats[fallback_id] = fallback_chat
                        st.session_state.active_chat_id = fallback_id
                    elif st.session_state.active_chat_id == chat_id:
                        st.session_state.active_chat_id = next(reversed(st.session_state.chats.keys()))
                    save_chats_to_disk(st.session_state.chats)
                    st.rerun()

    if st.button("🧹 Clear Current Chat", use_container_width=True):
        active_chat["messages"] = []
        active_chat["title"] = "New Chat"
        save_chats_to_disk(st.session_state.chats)
        st.rerun()

    st.divider()
    st.header("⚙️ Settings")
    model_name = st.selectbox(
        "Model",
        options=["gemini-3.5-flash-lite", "gemini-3.5-flash"],
        index=0,
    )
    st.session_state.voice_choice = st.selectbox(
        "Voice",
        options=list(VOICE_PRESETS.keys()),
        index=0,
    )
    mic_lang = st.selectbox(
        "Mic Language",
        options=["ur-PK", "hi-IN", "en-US", "en-GB"],
        index=0,
    )

    st.divider()
    st.header("📄 PDF Editor")
    uploaded_pdf = st.file_uploader("Upload PDF (max ~20MB)", type=["pdf"])
    pdf_instructions = st.text_area(
        "Instructions",
        placeholder="Fix grammar, summarize key points, and keep headings clear.",
    )
    if st.button("Generate Edited PDF"):
        if not uploaded_pdf:
            st.warning("Pehle ek PDF upload karein.")
        else:
            with st.spinner("PDF process ho rahi hai..."):
                pdf_text = extract_pdf_text(uploaded_pdf)
                prompt = (
                    f"Instructions: {pdf_instructions or 'Clean up and summarize this PDF.'}\n\n"
                    f"PDF Content:\n{pdf_text[:30000]}"
                )
                try:
                    res = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
                    )
                    edited_text = res.text or "No content generated."
                    st.session_state.edited_pdf_bytes = build_pdf_bytes(
                        f"Edited - {uploaded_pdf.name}", edited_text
                    )
                    st.success("Edited PDF taiyar hai!")
                except Exception as e:
                    st.error(f"PDF generate karne mein error: {e}")

    if st.session_state.edited_pdf_bytes:
        st.download_button(
            "⬇️ Download Edited PDF",
            data=st.session_state.edited_pdf_bytes,
            file_name="edited_muzaffar_ai.pdf",
            mime="application/pdf",
        )

    st.divider()
    uploaded_img = st.file_uploader("Attach Image (optional)", type=["png", "jpg", "jpeg", "webp"])

st.title("Muzaffar AI")
st.caption(f"Chat: {active_chat['title']} — Ask anything, upload PDF/images, and listen.")

for idx, msg in enumerate(active_chat["messages"]):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            speak_button(msg["content"], f"{st.session_state.active_chat_id}_{idx}", voice_label=st.session_state.voice_choice)

voice_input_bar(lang_code=mic_lang)

user_prompt = st.chat_input("Ask Muzaffar AI...")
if user_prompt:
    active_chat["messages"].append({"role": "user", "content": user_prompt})
    if active_chat["title"] == "New Chat":
        active_chat["title"] = user_prompt.strip()[:30] or "New Chat"

    with st.chat_message("user"):
        st.markdown(user_prompt)

    contents = []
    for m in active_chat["messages"][-8:]:
        contents.append(f"{m['role'].upper()}: {m['content']}")

    if uploaded_img is not None:
        img_bytes = uploaded_img.getvalue()
        contents.append(
            types.Part.from_bytes(data=img_bytes, mime_type=uploaded_img.type or "image/jpeg")
        )

    with st.chat_message("assistant"):
        with st.spinner("Soch raha hoon..."):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
                )
                reply = (resp.text or "").strip() or "Koi jawab nahi aaya."
            except Exception as e:
                reply = f"API Error: {e}"

        st.markdown(reply)
        active_chat["messages"].append({"role": "assistant", "content": reply})
        save_chats_to_disk(st.session_state.chats)
        speak_button(
            reply,
            f"{st.session_state.active_chat_id}_live_{len(active_chat['messages'])}",
            voice_label=st.session_state.voice_choice,
        )
