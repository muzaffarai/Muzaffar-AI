import io
import json
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

st.set_page_config(page_title="Muzaffar AI", page_icon="✨", layout="wide")

DEFAULT_MODEL = "gemini-3.5-flash-lite"
SYSTEM_PROMPT = (
    "You are Muzaffar AI, a helpful, concise, and accurate assistant. "
    "Reply in the same language the user uses unless asked otherwise."
)

VOICE_PRESETS = {
    "Female - Aria (Natural)": {"gender": "female", "hints": ["aria", "jenny", "michelle", "female"], "rate": 1.0, "pitch": 1.06},
    "Female - Zira (Clear)": {"gender": "female", "hints": ["zira", "samantha", "hazel", "female"], "rate": 1.0, "pitch": 1.08},
    "Female - Google EN/HI": {"gender": "female", "hints": ["google uk english female", "google हिन्दी", "heera", "swara", "female"], "rate": 0.98, "pitch": 1.05},
    "Female - Soft": {"gender": "female", "hints": ["samantha", "victoria", "clara", "female"], "rate": 0.95, "pitch": 1.12},
    "Male - Guy (Natural)": {"gender": "male", "hints": ["guy", "ryan", "christopher", "male"], "rate": 1.0, "pitch": 0.96},
    "Male - David (Classic)": {"gender": "male", "hints": ["david", "mark", "daniel", "male"], "rate": 1.0, "pitch": 0.92},
    "Male - Google EN": {"gender": "male", "hints": ["google uk english male", "rishi", "male"], "rate": 0.98, "pitch": 0.95},
    "Male - Deep": {"gender": "male", "hints": ["daniel", "george", "arthur", "male"], "rate": 0.94, "pitch": 0.86},
}


@st.cache_resource
def get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def get_api_key() -> str:
    if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
        return st.secrets["GEMINI_API_KEY"]
    return ""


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


def speak_button(text: str, key_suffix: str, voice_label: str):
    preset = VOICE_PRESETS.get(voice_label, VOICE_PRESETS["Female - Aria (Natural)"])
    safe_text = json.dumps(text[:4000])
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
      <span id="status_{key_suffix}" style="font-size:12px;opacity:0.8;"></span>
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

        if (!synth) {{
          statusEl.textContent = "TTS not supported";
          return;
        }}

        function pickVoice() {{
          const voices = synth.getVoices ? synth.getVoices() : [];
          if (!voices.length) return null;

          for (const h of hints) {{
            const match = voices.find(v => (v.name || "").toLowerCase().includes(h));
            if (match) return match;
          }}

          const fallbackHints = gender === "male"
            ? ["male", "david", "guy", "mark", "daniel"]
            : ["female", "aria", "zira", "jenny", "samantha", "heera", "swara"];

          for (const h of fallbackHints) {{
            const match = voices.find(v => (v.name || "").toLowerCase().includes(h));
            if (match) return match;
          }}
          return voices[0];
        }}

        playBtn.onclick = () => {{
          try {{
            synth.cancel();
            setTimeout(() => {{
              const u = new SpeechSynthesisUtterance(text);
              const chosen = pickVoice();
              if (chosen) u.voice = chosen;
              u.rate = {rate};
              u.pitch = {pitch};
              u.onerror = () => {{ statusEl.textContent = "Blocked/Error"; }};
              u.onend = () => {{ statusEl.textContent = ""; }};
              statusEl.textContent = chosen ? "Playing (" + chosen.name + ")" : "Playing...";
              synth.speak(u);
            }}, 80);
          }} catch (err) {{
            statusEl.textContent = "Error";
          }}
        }};

        stopBtn.onclick = () => {{
          synth.cancel();
          statusEl.textContent = "";
        }};
      }})();
    </script>
    """
    components.html(html, height=46)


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


def run_assistant_turn(client: genai.Client, model_name: str, prompt_text: str, uploaded_img):
    st.session_state.messages.append({"role": "user", "content": prompt_text})
    with st.chat_message("user"):
        st.markdown(prompt_text)

    contents = []
    for m in st.session_state.messages[-8:]:
        contents.append(f"{m['role'].upper()}: {m['content']}")

    if uploaded_img is not None:
        img_bytes = uploaded_img.getvalue()
        contents.append(
            types.Part.from_bytes(data=img_bytes, mime_type=uploaded_img.type or "image/jpeg")
        )

    with st.chat_message("assistant"):
        with st.spinner("سوچ رہا ہوں..."):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
                )
                reply = (resp.text or "").strip() or "کوئی جواب نہیں آیا۔"
            except Exception as e:
                reply = f"API Error: {e}"

        st.markdown(reply)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        speak_button(reply, f"live_{len(st.session_state.messages)}", voice_label=st.session_state.voice_choice)


api_key = get_api_key()
if not api_key:
    st.error("Streamlit Secrets میں `GEMINI_API_KEY` سیٹ نہیں ہے۔")
    st.stop()

client = get_client(api_key)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "edited_pdf_bytes" not in st.session_state:
    st.session_state.edited_pdf_bytes = None
if "voice_choice" not in st.session_state:
    st.session_state.voice_choice = "Female - Aria (Natural)"

with st.sidebar:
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
    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.header("📄 PDF Editor")
    uploaded_pdf = st.file_uploader("Upload PDF (max ~20MB)", type=["pdf"])
    pdf_instructions = st.text_area(
        "Instructions",
        placeholder="Fix grammar, summarize key points, and keep headings clear.",
    )
    if st.button("Generate Edited PDF"):
        if not uploaded_pdf:
            st.warning("پہلے ایک PDF اپلوڈ کریں۔")
        else:
            with st.spinner("PDF پروسس ہو رہی ہے..."):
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
                    st.success("Edited PDF تیار ہے!")
                except Exception as e:
                    st.error(f"PDF جنریٹ کرنے میں ایرر: {e}")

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
st.caption("Ask anything (type or speak), upload PDF/images, download edited PDF, and listen to responses.")

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            speak_button(msg["content"], f"hist_{idx}", voice_label=st.session_state.voice_choice)

voice_input_bar(lang_code=mic_lang)

user_prompt = st.chat_input("Ask Muzaffar AI...")
if user_prompt:
    run_assistant_turn(client, model_name, user_prompt, uploaded_img)
