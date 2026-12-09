from __future__ import annotations

import base64
import io
import json
import re
import tempfile
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import edge_tts
import streamlit as st
from gtts import gTTS
from pypdf import PdfReader


APP_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = APP_DIR / "conversions"
HISTORY_FILE = OUTPUT_DIR / "history.json"
OUTPUT_DIR.mkdir(exist_ok=True)

LANGUAGES = {
    "English": "en",
    "Hindi": "hi",
    "Telugu": "te",
    "Tamil": "ta",
    "Kannada": "kn",
    "Malayalam": "ml",
    "Bengali": "bn",
    "Marathi": "mr",
    "Gujarati": "gu",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
}
VOICE_OPTIONS = {
    "English": [
        {"label": "Neerja · Indian English · female", "engine": "edge", "voice": "en-IN-NeerjaNeural"},
        {"label": "Prabhat · Indian English · male", "engine": "edge", "voice": "en-IN-PrabhatNeural"},
        {"label": "Aarav · Indian English · male", "engine": "edge", "voice": "en-IN-AaravNeural"},
    ],
    "Hindi": [
        {"label": "Swara · female", "engine": "edge", "voice": "hi-IN-SwaraNeural"},
        {"label": "Madhur · male", "engine": "edge", "voice": "hi-IN-MadhurNeural"},
        {"label": "Aarav · male", "engine": "edge", "voice": "hi-IN-AaravNeural"},
    ],
    "Telugu": [
        {"label": "Shruti · female", "engine": "edge", "voice": "te-IN-ShrutiNeural"},
        {"label": "Mohan · male", "engine": "edge", "voice": "te-IN-MohanNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Tamil": [
        {"label": "Pallavi · female", "engine": "edge", "voice": "ta-IN-PallaviNeural"},
        {"label": "Valluvar · male", "engine": "edge", "voice": "ta-IN-ValluvarNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Kannada": [
        {"label": "Sapna · female", "engine": "edge", "voice": "kn-IN-SapnaNeural"},
        {"label": "Gagan · male", "engine": "edge", "voice": "kn-IN-GaganNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Malayalam": [
        {"label": "Sobhana · female", "engine": "edge", "voice": "ml-IN-SobhanaNeural"},
        {"label": "Midhun · male", "engine": "edge", "voice": "ml-IN-MidhunNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Bengali": [
        {"label": "Tanishaa · female", "engine": "edge", "voice": "bn-IN-TanishaaNeural"},
        {"label": "Bashkar · male", "engine": "edge", "voice": "bn-IN-BashkarNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Marathi": [
        {"label": "Aarohi · female", "engine": "edge", "voice": "mr-IN-AarohiNeural"},
        {"label": "Manohar · male", "engine": "edge", "voice": "mr-IN-ManoharNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Gujarati": [
        {"label": "Dhwani · female", "engine": "edge", "voice": "gu-IN-DhwaniNeural"},
        {"label": "Niranjan · male", "engine": "edge", "voice": "gu-IN-NiranjanNeural"},
        {"label": "Google narrator", "engine": "google", "voice": ""},
    ],
    "Spanish": [
        {"label": "Elvira · Spain · female", "engine": "edge", "voice": "es-ES-ElviraNeural"},
        {"label": "Alvaro · Spain · male", "engine": "edge", "voice": "es-ES-AlvaroNeural"},
        {"label": "Dalia · Mexico · female", "engine": "edge", "voice": "es-MX-DaliaNeural"},
    ],
    "French": [
        {"label": "Denise · France · female", "engine": "edge", "voice": "fr-FR-DeniseNeural"},
        {"label": "Henri · France · male", "engine": "edge", "voice": "fr-FR-HenriNeural"},
        {"label": "Sylvie · Canada · female", "engine": "edge", "voice": "fr-CA-SylvieNeural"},
    ],
    "German": [
        {"label": "Katja · Germany · female", "engine": "edge", "voice": "de-DE-KatjaNeural"},
        {"label": "Conrad · Germany · male", "engine": "edge", "voice": "de-DE-ConradNeural"},
        {"label": "Ingrid · Austria · female", "engine": "edge", "voice": "de-AT-IngridNeural"},
    ],
}


def image_data_uri(filename: str) -> str:
    """Embed a local SVG illustration so the app does not rely on image URLs."""
    image_path = APP_DIR / "assets" / filename
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


st.set_page_config(
    page_title="Text to audiobook maker",
    page_icon=":material/headphones:",
    layout="wide",
)


def read_history() -> list[dict[str, Any]]:
    """Load saved conversion details, recovering cleanly from an empty file."""
    try:
        records = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return records if isinstance(records, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def write_history(records: list[dict[str, Any]]) -> None:
    """Save conversion history using a temporary file to avoid partial writes."""
    temporary = HISTORY_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(records, indent=2), encoding="utf-8")
    temporary.replace(HISTORY_FILE)


def delete_conversion(conversion_id: str) -> None:
    """Remove one conversion and its audio files from the local history."""
    records = read_history()
    target = next((item for item in records if item.get("id") == conversion_id), None)
    if target is None:
        return

    output_root = OUTPUT_DIR.resolve()
    for audio_item in target.get("audio_files", []):
        filename = audio_item.get("filename", "")
        audio_path = (OUTPUT_DIR / filename).resolve()
        if audio_path.parent == output_root and audio_path.is_file():
            audio_path.unlink()

    write_history([item for item in records if item.get("id") != conversion_id])


def extract_pdf_text(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(pages).strip()


def clean_text(text: str) -> str:
    """Tidy common PDF line breaks while preserving paragraph boundaries."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?<=[A-Za-z,;])[-\u00ad]\n(?=[a-z])", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_chapters(text: str, max_chars: int = 4500) -> list[tuple[str, str]]:
    """Split on recognizable headings, or group paragraphs into readable parts."""
    lines = [line.strip() for line in clean_text(text).splitlines()]
    heading = re.compile(
        r"^(?:#{1,3}\s+)?(?:(?:chapter|part|section)\s+[\w.-]+\b.*|"
        r"\d+(?:\.\d+)*\s+\S.*)$",
        re.IGNORECASE,
    )
    heading_positions = [i for i, line in enumerate(lines) if line and heading.match(line)]

    chunks: list[tuple[str, str]] = []
    if len(heading_positions) >= 2:
        start = 0
        current_title = "Introduction"
        for position in heading_positions:
            before = "\n".join(lines[start:position]).strip()
            if before:
                chunks.append((current_title, before))
            current_title = re.sub(r"^#{1,3}\s+", "", lines[position]).strip()
            start = position + 1
        remainder = "\n".join(lines[start:]).strip()
        if remainder:
            chunks.append((current_title, remainder))
    else:
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", "\n".join(lines)) if part.strip()]
        if not paragraphs:
            return []
        group: list[str] = []
        size = 0
        part_number = 1
        for paragraph in paragraphs:
            if group and size + len(paragraph) + 2 > max_chars:
                chunks.append((f"Part {part_number}", "\n\n".join(group)))
                part_number += 1
                group, size = [], 0
            while len(paragraph) > max_chars:
                head = paragraph[:max_chars].rsplit(" ", 1)[0]
                if not head:
                    head = paragraph[:max_chars]
                chunks.append((f"Part {part_number}", head))
                part_number += 1
                paragraph = paragraph[len(head):].strip()
            if paragraph:
                group.append(paragraph)
                size += len(paragraph) + 2
        if group:
            chunks.append((f"Part {part_number}", "\n\n".join(group)))

    # Break exceptionally long headed chapters into smaller speech-friendly files.
    finished: list[tuple[str, str]] = []
    for title, body in chunks:
        if len(body) <= max_chars:
            finished.append((title, body))
            continue
        sentences = re.split(r"(?<=[.!?])\s+", body)
        group: list[str] = []
        size = 0
        part = 1
        for sentence in sentences:
            if group and size + len(sentence) + 1 > max_chars:
                finished.append((f"{title} — part {part}", " ".join(group)))
                group, size = [], 0
                part += 1
            group.append(sentence)
            size += len(sentence) + 1
        if group:
            finished.append((f"{title} — part {part}", " ".join(group)))
    return finished


def short_version(text: str) -> str:
    """Make a short extractive version from the opening sentences."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    selected = [sentence.strip() for sentence in sentences if sentence.strip()][:2]
    return " ".join(selected) if selected else text[:500].strip()


def safe_filename(title: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_")
    return cleaned[:48] or "chapter"


def make_mp3(text: str, language_code: str, slow: bool, voice: dict[str, str]) -> bytes:
    """Create a louder MP3 with the selected neural voice or Google voice."""
    if voice["engine"] == "edge":
        rate = "-15%" if slow else "+0%"
        with tempfile.TemporaryDirectory(prefix="audiobook_tts_") as folder:
            audio_path = Path(folder) / "chapter.mp3"
            edge_tts.Communicate(
                text=text,
                voice=voice["voice"],
                rate=rate,
                # Use the service's highest supported output level so quiet
                # narration is easier to hear from the in-page player.
                volume="+50%",
            ).save_sync(str(audio_path))
            audio_bytes = audio_path.read_bytes()
        if len(audio_bytes) < 1024:
            raise RuntimeError("The speech service returned an empty audio track.")
        return audio_bytes

    buffer = io.BytesIO()
    gTTS(text=text, lang=language_code, slow=slow).write_to_fp(buffer)
    audio_bytes = buffer.getvalue()
    if len(audio_bytes) < 1024:
        raise RuntimeError("The speech service returned an empty audio track.")
    return audio_bytes


def make_zip(files: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files:
            archive.writestr(name, content)
    return buffer.getvalue()


def render_saved_conversion(record: dict[str, Any], show_header: bool = True) -> None:
    if show_header:
        st.subheader(record.get("title", "Audiobook"))
        st.caption(f"{record.get('created_at', '')} · {record.get('language', 'English')} · {record.get('voice', 'Default voice')}")
    audio_items = record.get("audio_files", [])
    if not audio_items:
        st.info("This saved conversion has no playable audio files.")
        return
    files_for_zip: list[tuple[str, bytes]] = []
    for item in audio_items:
        audio_path = OUTPUT_DIR / item.get("filename", "")
        if not audio_path.is_file():
            continue
        audio_bytes = audio_path.read_bytes()
        files_for_zip.append((audio_path.name, audio_bytes))
        with st.container(border=True):
            st.markdown(f"**{item.get('title', 'Chapter')}**")
            # Streamlit's built-in player stays in this window and serves MP3 with its standard MIME type.
            st.audio(
                audio_bytes,
                format="audio/mpeg",
                alt=f"Audio for {item.get('title', 'chapter')}",
            )
            st.caption("Press ▶ to listen here. If it is still quiet, raise the player and computer volume.")
            st.download_button(
                "Download MP3",
                data=audio_bytes,
                file_name=audio_path.name,
                mime="audio/mpeg",
                icon=":material/download:",
                key=f"download_{record['id']}_{audio_path.name}",
            )
    if files_for_zip:
        st.download_button(
            "Download all chapters as ZIP",
            data=make_zip(files_for_zip),
            file_name=f"{safe_filename(record.get('title', 'audiobook'))}.zip",
            mime="application/zip",
            icon=":material/folder_zip:",
            key=f"zip_{record['id']}",
        )


hero_image = image_data_uri("reader_headphones.svg")
wide_image = image_data_uri("book_and_sound.svg")
st.html("""
<style>
.editorial-note {background:#111715;color:#f8f7f1;padding:.6rem 1rem;text-align:center;
  letter-spacing:.17em;font:700 .72rem Arial,sans-serif;margin-bottom:1.2rem;}
.editorial-note span {color:#d8ed79;padding:0 .8rem;}
.masthead {font-family:Impact,"Arial Narrow",sans-serif;font-size:clamp(4.5rem,12vw,10.5rem);
  letter-spacing:-.035em;line-height:.78;text-transform:uppercase;color:#111715;margin:.35rem 0 1.1rem;}
.masthead .second {display:block;text-align:right;color:#24594c;}
.editorial-meta {display:flex;justify-content:space-between;gap:1rem;border-top:2px solid #111715;
  padding:.55rem 0 .75rem;color:#43524b;text-transform:uppercase;font:700 .7rem Arial,sans-serif;letter-spacing:.08em;}
.editorial-copy {padding:.4rem .2rem;color:#18201d;}
.editorial-copy .eyebrow {font:700 .68rem Arial,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:#24594c;}
.editorial-copy h2 {font:800 1.28rem Arial,sans-serif;margin:.65rem 0 .45rem;}
.editorial-copy p {font: .9rem/1.6 Arial,sans-serif;color:#48534d;margin:0 0 .6rem;}
.editorial-copy small {font:700 .68rem Arial,sans-serif;letter-spacing:.1em;color:#52625a;}
.hero-frame {border:1px solid #d5d8ce;padding:.5rem;background:#e9eddf;}
.hero-frame img {display:block;width:100%;height:auto;}
.studio-panel {margin:1.8rem 0 1.2rem;background:#111715;color:#f5f3eb;padding:1.4rem 1.5rem 1.2rem;}
.studio-kicker {font:700 .66rem Arial,sans-serif;letter-spacing:.19em;text-transform:uppercase;color:#d8ed79;}
.studio-title {font:800 clamp(1.5rem,3vw,2.25rem) Arial,sans-serif;letter-spacing:-.04em;margin:.3rem 0 1rem;}
.studio-grid {display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;}
.studio-step {border-top:1px solid #59615b;padding:.55rem 0 .2rem;}
.studio-number {font:900 clamp(3.8rem,9vw,7rem)/.9 Impact,"Arial Narrow",sans-serif;color:#d8ed79;letter-spacing:-.04em;}
.studio-step h3 {font:800 1rem Arial,sans-serif;text-transform:uppercase;margin:.45rem 0;}
.studio-step p {font: .8rem/1.5 Arial,sans-serif;color:#c6cbc2;max-width:25rem;margin:0;}
.bottom-art img {display:block;width:100%;height:auto;margin:1rem 0 1.25rem;}
@media(max-width:720px) {
  .masthead {font-size:4.4rem;}
  .studio-grid {grid-template-columns:1fr;}
  .editorial-meta {font-size:.58rem;}
}
</style>
<div class="editorial-note"><span>✦</span> A READING ROOM FOR EVERYWHERE <span>✦</span></div>
<div class="masthead">READ.<span class="second">LISTEN.</span></div>
<div class="editorial-meta"><span>Text to audiobook maker</span><span>Python hackathon · 2026–27</span><span>Notes / narration / on the go</span></div>
""")

intro_left, portrait, intro_right = st.columns([0.9, 1.45, 0.9], vertical_alignment="center", gap="medium")
intro_left.html("""
<div class="editorial-copy">
 <span class="eyebrow">A place to listen</span>
 <h2>Your notes, out loud.</h2>
 <p>Listen to your notes while travelling. Turn a PDF, text file, or article into audio chapters.</p>
 <small>01 / EXPLORE THE STUDIO</small>
</div>
""")
portrait.html(f"""
<div class="hero-frame"><img src="{hero_image}" alt="Illustration of a reader listening to an audiobook" /></div>
""")
intro_right.html("""
<div class="editorial-copy">
 <span class="eyebrow">About this project</span>
 <h2>Read at your pace.</h2>
 <p>Choose a language and speaking speed, listen to each chapter in the app, or take the MP3s with you.</p>
 <small>PDF · TEXT · AUDIO</small>
</div>
""")

st.html("""
<div class="studio-panel">
 <div class="studio-kicker">From page to playback</div>
 <div class="studio-title">A few steps between you and the story.</div>
 <div class="studio-grid">
  <section class="studio-step"><div class="studio-number">01</div><h3>Bring your text</h3><p>Upload a PDF or TXT file, or paste an article. The app looks for chapter headings.</p></section>
  <section class="studio-step"><div class="studio-number">02</div><h3>Find your voice</h3><p>Choose a narration language and pace. The app turns each chapter into a separate track.</p></section>
  <section class="studio-step"><div class="studio-number">03</div><h3>Take it with you</h3><p>Listen in the app, save individual MP3s, or download the full audiobook as a ZIP.</p></section>
 </div>
</div>
""")

st.markdown("#### The listening desk")
st.caption("Make a new audiobook or revisit something you have already converted.")
st.html(f"""<div class="bottom-art"><img src="{wide_image}" alt="Illustration of an open book sending sound waves across a dark green background" /></div>""")
st.divider()

page = st.segmented_control(
    "Choose a section",
    ["Create audiobook", "Past conversions"],
    default="Create audiobook",
    key="main_section",
)

if page == "Create audiobook":
    left, right = st.columns([1.45, 1], gap="large")
    with left:
        st.subheader("Add your text")
        source_mode = st.segmented_control(
            "Text source",
            ["Paste text", "Upload a file"],
            default="Paste text",
            key="source_mode",
        )
        uploaded_text = ""
        if source_mode == "Upload a file":
            upload = st.file_uploader("Choose a text or PDF file", type=["txt", "pdf"])
            if upload is not None:
                try:
                    if upload.name.lower().endswith(".pdf"):
                        uploaded_text = extract_pdf_text(upload.getvalue())
                        if not uploaded_text:
                            st.warning("No selectable text was found in this PDF. Scanned PDFs need OCR first.")
                    else:
                        uploaded_text = upload.getvalue().decode("utf-8", errors="replace")
                except Exception as exc:
                    st.error(f"Could not read that file: {exc}")

        initial_text = uploaded_text or st.session_state.get("draft_text", "")
        with st.form("audiobook_form"):
            title = st.text_input("Audiobook title", value="My audiobook", max_chars=80)
            source_text = st.text_area(
                "Text to convert",
                value=initial_text,
                height=250,
                placeholder="Paste your notes or article here, or upload a PDF/TXT file above.",
                help="The app looks for chapter headings. If it cannot find any, it groups paragraphs into parts.",
            )
            st.session_state["draft_text"] = source_text
            submitted = st.form_submit_button(
                "Create audiobook",
                type="primary",
                icon=":material/graphic_eq:",
                width="stretch",
            )

    with right:
        st.subheader("Listening settings")
        language_name = st.selectbox("Narration language", list(LANGUAGES.keys()), index=0)
        voice_choices = VOICE_OPTIONS[language_name]
        voice_labels = [voice["label"] for voice in voice_choices]
        voice_name = st.selectbox("Narrator voice", voice_labels, index=0)
        selected_voice = next(voice for voice in voice_choices if voice["label"] == voice_name)
        pace = st.selectbox("Speaking pace", ["Normal", "Slower"], index=0)
        make_short = st.checkbox("Also create a short listening version", value=False)
        st.info(
            "Neural narration is generated online at a boosted volume. Choose a voice that matches your text language. "
            "Your documents and saved audio stay in this project folder.",
            icon=":material/info:",
        )
        st.markdown("**Included features**")
        st.markdown(
            "- PDF, text-file, or pasted-text input\n"
            "- Automatic chapter detection\n"
            "- In-page audio players\n"
            "- Individual MP3 and ZIP downloads\n"
            "- Saved conversion history"
        )

    if submitted:
        text_to_read = clean_text(source_text)
        if not title.strip():
            st.error("Please enter a title for this audiobook.")
        elif len(text_to_read) < 30:
            st.error("Please add at least 30 characters of text before creating audio.")
        else:
            chapters = split_chapters(text_to_read)
            if not chapters:
                st.error("I couldn't find readable text to convert.")
            else:
                conversion_id = uuid.uuid4().hex[:10]
                audio_files: list[dict[str, str]] = []
                speech_jobs: list[tuple[str, str]] = []
                for chapter_title, chapter_text in chapters:
                    speech_jobs.append((chapter_title, chapter_text))
                    if make_short:
                        speech_jobs.append((f"{chapter_title} — short version", short_version(chapter_text)))

                try:
                    with st.status("Creating your audiobook…", expanded=True) as status:
                        st.write(f"Preparing {len(speech_jobs)} audio track(s). Keep this page open.")
                        for index, (chapter_title, chapter_text) in enumerate(speech_jobs, start=1):
                            st.write(f"Generating track {index} of {len(speech_jobs)}: {chapter_title}")
                            audio_bytes = make_mp3(
                                chapter_text,
                                LANGUAGES[language_name],
                                pace == "Slower",
                                selected_voice,
                            )
                            filename = f"{conversion_id}_{index:02d}_{safe_filename(chapter_title)}.mp3"
                            (OUTPUT_DIR / filename).write_bytes(audio_bytes)
                            audio_files.append({"title": chapter_title, "filename": filename})
                        status.update(label="Audiobook ready", state="complete", expanded=False)

                    record = {
                        "id": conversion_id,
                        "title": title.strip(),
                        "created_at": datetime.now().astimezone().strftime("%d %b %Y, %I:%M %p"),
                        "language": language_name,
                        "voice": voice_name,
                        "pace": pace,
                        "audio_files": audio_files,
                    }
                    records = read_history()
                    records.insert(0, record)
                    write_history(records)
                    st.session_state["active_conversion"] = record["id"]
                    st.success("Your audio chapters are ready. Play them here or download the MP3 files.")
                    render_saved_conversion(record, show_header=False)
                except Exception as exc:
                    st.error(
                        "Audio creation did not finish. Check your internet connection and try again. "
                        f"Technical detail: {exc}"
                    )

else:
    st.subheader("Past conversions")
    history = read_history()
    if not history:
        st.info("Your past audiobooks will appear here after you create one.")
    else:
        for record in history:
            label = f"{record.get('title', 'Audiobook')} · {record.get('created_at', '')}"
            conversion_id = str(record.get("id", ""))
            with st.expander(label):
                render_saved_conversion(record, show_header=False)
                if st.button("Delete this conversion", key=f"delete_{conversion_id}", icon=":material/delete:"):
                    st.session_state["confirm_delete_id"] = conversion_id
                if st.session_state.get("confirm_delete_id") == conversion_id:
                    st.warning("This will delete this audiobook and its saved MP3 tracks from this computer.")
                    confirm_column, cancel_column = st.columns(2)
                    if confirm_column.button(
                        "Delete permanently",
                        type="primary",
                        key=f"confirm_delete_{conversion_id}",
                    ):
                        delete_conversion(conversion_id)
                        st.session_state.pop("confirm_delete_id", None)
                        st.rerun()
                    if cancel_column.button("Cancel", key=f"cancel_delete_{conversion_id}"):
                        st.session_state.pop("confirm_delete_id", None)
                        st.rerun()

st.divider()
st.caption("Made for the Python Hackathon · Your conversion history and audio are saved locally in this folder.")
