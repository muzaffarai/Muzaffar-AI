import os
from io import BytesIO
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_NAME = "Muzaffar AI"  # یہاں اپنا نام رکھیں

st.set_page_config(page_title=APP_NAME, layout="centered")
st.title(APP_NAME)
st.caption("Ask anything, attach files, take a photo, or record voice.")


def get_api_key():
    # 1) Cloud / environment secret (recommended for deployment)
    env_key = os.getenv("GEMINI_API_KEY")
    if env_key and env_key.strip():
        return env_key.strip()
    try:
        if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"].strip():
            return st.secrets["GEMINI_API_KEY"].strip()
    except Exception:
        pass

    # 2) Local key.txt fallback
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for name in ("key.txt", "key.txt.txt"):
        path = os.path.join(base_dir, name)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                val = f.read().strip()
                if val:
                    return val
    return None


api_key = get_api_key()
if not api_key:
    st.error("API key not found. Add GEMINI_API_KEY in secrets/env or key.txt.")
    st.stop()

client = genai.Client(api_key=api_key)

# Composer bar: @ menu + question input + send
c_menu, c_input, c_send = st.columns([1, 7, 1.5], vertical_alignment="bottom")

with c_menu:
    with st.popover("@"):
        pdf_file = st.file_uploader("Upload PDF", type=["pdf"], key="pdf_up")
        img_file = st.file_uploader(
            "Upload Picture", type=["png", "jpg", "jpeg", "webp"], key="img_up"
        )
        enable_cam = st.checkbox("Take Photo (Camera)", value=False, key="cam_toggle")
        cam_photo = st.camera_input("Capture photo", key="cam_in") if enable_cam else None

with c_input:
    query = st.text_input(
        "Message",
        placeholder=f"Ask {APP_NAME}...",
        label_visibility="collapsed",
    )

with c_send:
    send_clicked = st.button("Send", use_container_width=True)

# Voice input right below the composer
mic_audio = st.audio_input("Voice") if hasattr(st, "audio_input") else None

chosen_image = cam_photo if cam_photo is not None else img_file
if chosen_image is not None:
    st.image(chosen_image, caption="Attached image", use_container_width=True)
if pdf_file is not None:
    st.caption(f"Attached PDF: {pdf_file.name}")
if mic_audio is not None:
    st.audio(mic_audio)


def extract_pdf_text(uploaded_pdf) -> str:
    reader = PdfReader(BytesIO(uploaded_pdf.getvalue()))
    pages = [
        (page.extract_text() or "").strip()
        for page in reader.pages
        if (page.extract_text() or "").strip()
    ]
    return "\n\n".join(pages)


if send_clicked:
    contents = []
    if query and query.strip():
        contents.append(query.strip())
    else:
        contents.append("Analyze the attached media/files and answer clearly.")

    if pdf_file is not None:
        pdf_text = extract_pdf_text(pdf_file)
        if pdf_text:
            contents.append(f"PDF Content:\n{pdf_text[:25000]}")
        else:
            st.warning("Could not extract text from PDF (it may be scanned).")

    if chosen_image is not None:
        contents.append(
            types.Part.from_bytes(
                data=chosen_image.getvalue(),
                mime_type=getattr(chosen_image, "type", None) or "image/jpeg",
            )
        )

    if mic_audio is not None:
        contents.append(
            types.Part.from_bytes(
                data=mic_audio.getvalue(),
                mime_type=getattr(mic_audio, "type", None) or "audio/wav",
            )
        )

    with st.spinner("Thinking..."):
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=contents,
        )
        st.markdown("### Response")
        st.write(response.text)