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


def speak_button(
    text: str,
    key_suffix: str,
    voice_pref: str = "female",
    rate: float = 1.0,
    pitch: float = 1.05,
):
    safe_text = json.dumps(text[:4000])
    pref = json.dumps(voice_pref)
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
        const pref = {pref};

        if (!synth) {{
          statusEl.textContent = "TTS not supported";
          return;
        }}

        function pickVoice() {{
          const voices = synth.getVoices ? synth.getVoices() : [];
          if (!voices.length) return null;
          const femaleHints = [
            "aria", "zira", "jenny", "samantha",
            "google uk english female", "google us english",
            "heera", "swara", "female"
          ];
          const maleHints = ["guy", "david", "mark", "daniel", "male"];
          const hints = pref === "male" ? maleHints : femaleHints;

          for (const h of hints) {{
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


api_key = get_api_key()
if not api_key:
    st.error("Streamlit Secrets میں `GEMINI_API_KEY` سیٹ نہیں ہے۔")
    st.stop()

client = get_client(api_key)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "edited_pdf_bytes" not in st.session_state:
    st.session_state.edited_pdf_bytes = None

with st.sidebar:
    st.header("⚙️ Settings")
    model_name = st.selectbox(
        "Model",
        options=["gemini-3.5-flash-lite", "gemini-3.5-flash"],
        index=0,
    )
    voice_pref = st.selectbox(
        "Voice",
        options=["female", "male"],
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
st.caption("Ask anything, upload PDF/images, download edited PDF, and listen to responses.")

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            speak_button(msg["content"], f"hist_{idx}", voice_pref=voice_pref)

user_prompt = st.chat_input("Ask Muzaffar AI...")
if user_prompt:
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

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
        speak_button(reply, f"live_{len(st.session_state.messages)}", voice_pref=voice_pref)
