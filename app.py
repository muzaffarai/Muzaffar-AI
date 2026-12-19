import io
import json
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

st.set_page_config(page_title="Muzaffar AI", page_icon="✨", layout="wide")

SYSTEM_PROMPT = """
You are Muzaffar AI, a helpful, clear, and concise assistant.
- Answer in the same language the user uses (Urdu, Roman Urdu, Hindi, or English).
- When the user asks to edit a PDF, give a brief summary of changes first, then provide the clean revised text clearly.
- Keep responses practical and well-structured.
"""

def get_client():
    api_key = st.secrets.get("GEMINI_API_KEY", "")
    if not api_key:
        st.error("GEMINI_API_KEY Streamlit Secrets میں موجود نہیں ہے۔")
        st.stop()
    return genai.Client(api_key=api_key)

def extract_pdf_text(uploaded_file) -> str:
    reader = PdfReader(uploaded_file)
    parts = []
    for i, page in enumerate(reader.pages, start=1):
        txt = page.extract_text() or ""
        parts.append(f"--- Page {i} ---\n{txt}")
    return "\n".join(parts).strip()

def build_pdf_bytes(title: str, body_text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    margin = 50
    y = height - margin

    c.setFont("Helvetica-Bold", 14)
    c.drawString(margin, y, title[:90])
    y -= 28

    c.setFont("Helvetica", 10)
    for line in body_text.splitlines():
        wrapped = [line[i:i+92] for i in range(0, max(len(line), 1), 92)]
        for chunk in wrapped:
            if y < margin + 20:
                c.showPage()
                c.setFont("Helvetica", 10)
                y = height - margin
            c.drawString(margin, y, chunk)
            y -= 14

    c.save()
    buf.seek(0)
    return buf.read()

def speak_button(text: str, key_suffix: str):
    safe_text = json.dumps(text)
    html = f"""
    <div style="display:flex; gap:8px; margin-top:4px;">
      <button onclick="speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance({safe_text}); u.lang='ur-PK'; speechSynthesis.speak(u);"
              style="padding:4px 10px; border-radius:6px; border:1px solid #555; background:#222; color:#fff; cursor:pointer;">
        🔊 Listen
      </button>
      <button onclick="speechSynthesis.cancel();"
              style="padding:4px 10px; border-radius:6px; border:1px solid #555; background:#222; color:#fff; cursor:pointer;">
        ⏹ Stop
      </button>
    </div>
    """
    st.components.v1.html(html, height=42, key=f"tts_{key_suffix}")

st.title("Muzaffar AI")
st.caption("Ask anything, upload PDF/images, download edited PDF, and listen to responses.")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "edited_pdf_bytes" not in st.session_state:
    st.session_state.edited_pdf_bytes = None

with st.sidebar:
    st.subheader("PDF Editor")
    pdf_file = st.file_uploader("Upload PDF to edit", type=["pdf"])
    edit_instruction = st.text_area(
        "Edit instructions",
        placeholder="Example: Fix grammar, summarize key points, and keep headings clear."
    )
    if st.button("Generate Edited PDF", use_container_width=True):
        if not pdf_file:
            st.warning("پہلے PDF فائل اپلوڈ کریں۔")
        else:
            with st.spinner("PDF ایڈٹ ہو رہا ہے..."):
                source_text = extract_pdf_text(pdf_file)
                client = get_client()
                prompt = (
                    f"Edit this PDF content based on instructions: {edit_instruction or 'Clean and improve'}\n\n"
                    f"CONTENT:\n{source_text[:15000]}"
                )
                resp = client.models.generate_content(
                    model="gemini-3.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
                )
                revised_text = resp.text or ""
                st.session_state.edited_pdf_bytes = build_pdf_bytes("Muzaffar AI - Edited PDF", revised_text)
                st.session_state.messages.append({"role": "assistant", "content": revised_text})
                st.success("ایڈٹ شدہ PDF تیار ہے!")

    if st.session_state.edited_pdf_bytes:
        st.download_button(
            label="⬇️ Download Edited PDF",
            data=st.session_state.edited_pdf_bytes,
            file_name="muzaffar_ai_edited.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            speak_button(msg["content"], str(idx))

user_input = st.chat_input("Ask Muzaffar AI...")
if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    client = get_client()
    history_contents = [
        types.Content(role="user" if m["role"] == "user" else "model", parts=[types.Part.from_text(text=m["content"])])
        for m in st.session_state.messages
    ]
    with st.chat_message("assistant"):
        with st.spinner("سوچ رہا ہے..."):
            resp = client.models.generate_content(
                model="gemini-3.5-flash",
                contents=history_contents,
                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
            )
            reply = resp.text or ""
            st.markdown(reply)
            speak_button(reply, f"live_{len(st.session_state.messages)}")
    st.session_state.messages.append({"role": "assistant", "content": reply})
