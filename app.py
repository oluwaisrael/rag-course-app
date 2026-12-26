import io
import os

import streamlit as st
from google import genai
from sentence_transformers import CrossEncoder, SentenceTransformer

from agent import Tutor
from config import EMBEDDING_MODEL, GEMINI_MODEL, MAX_CHUNKS, MAX_UPLOAD_MB, RERANKER_MODEL
from extract import SUPPORTED, extract_and_chunk_all, read_file
from retrieval import Library
from solver import calculate
from wiki_fallback import wikipedia_search

st.set_page_config(page_title="Derin's Academic Assistant", layout="wide")

UPLOADS = "Your uploads"
TOOL_NAMES = {
    "search_notes": "Searched your notes",
    "calculate": "Calculated",
    "search_wikipedia": "Checked Wikipedia",
}


# Shared by everybody, so only the course files in data/ go in here.
@st.cache_resource
def load_models():
    return SentenceTransformer(EMBEDDING_MODEL), CrossEncoder(RERANKER_MODEL)


@st.cache_resource
def load_course_library():
    chunks = extract_and_chunk_all()
    return Library.build(chunks, load_models()[0]) if chunks else None


def show_extras(message):
    """The working and the exact source passages behind an answer."""
    sources, steps = message.get("sources", []), message.get("steps", [])
    if any(source["kind"] == "wikipedia" for source in sources):
        st.warning("Some of this no dey your course material, Derin got it from Wikipedia sha.")
    if steps:
        with st.expander(f"How I got this ({len(steps)} steps)"):
            for step in steps:
                output = step["output"]
                st.markdown(f"**{TOOL_NAMES.get(step['tool'], step['tool'])}**")
                st.code(step["input"], language="python" if step["tool"] == "calculate" else None)
                if "error" in output:
                    st.caption(f"Didn't work: {output['error']}")
                elif "output" in output:
                    st.code(output["output"], language=None, wrap_lines=True)
                else:
                    st.caption(f"{len(output['results'])} passages found")
    if sources:
        with st.expander(f"Sources ({len(sources)})"):
            for source in sources:
                st.markdown(f"**[{source['label']}] {source['title']}**")
                if source["url"]:
                    st.markdown(source["url"])
                st.text(source["text"])


embedder, reranker = load_models()
library = load_course_library()

# Uploads live in this student's session only: never on disk, never shared.
if "messages" not in st.session_state:
    st.session_state.messages = []
if "uploads" not in st.session_state:
    st.session_state.uploads = {}

st.sidebar.title(" These are Your Courses/Files man!")

uploaded_files = st.sidebar.file_uploader(
    "Upload your course materials (PDF, Word, Markdown or text):",
    type=[extension.lstrip(".") for extension in SUPPORTED],
    accept_multiple_files=True,
)

current = {}
for uploaded in uploaded_files or []:
    if uploaded.size > MAX_UPLOAD_MB * 1024 * 1024:
        st.sidebar.error(f"{uploaded.name} is over {MAX_UPLOAD_MB}MB, abeg split it.")
        continue
    key = uploaded.file_id
    if key not in st.session_state.uploads:
        try:
            with st.spinner(f"Reading {uploaded.name}..."):
                chunks = read_file(io.BytesIO(uploaded.getvalue()), uploaded.name, UPLOADS)
                if len(chunks) > MAX_CHUNKS:
                    st.sidebar.warning(f"{uploaded.name} is very long, only the first part was read.")
                    chunks = chunks[:MAX_CHUNKS]
                st.session_state.uploads[key] = Library.build(chunks, embedder) if chunks else None
        except Exception as error:
            st.sidebar.error(f"Couldn't read {uploaded.name}: {error}")
            continue
    current[key] = st.session_state.uploads[key]
    if current[key] is None:
        st.sidebar.warning(f"No text found in {uploaded.name}. If it's a scan, I can't read it yet.")
st.session_state.uploads = current  # a removed file is forgotten

for extra in current.values():
    if extra is not None:
        library = library.plus(extra) if library else extra

selected_files = set()
if library:
    st.sidebar.markdown("### Files to Search:")
    for file in library.files:
        if st.sidebar.checkbox(file, value=True, key=f"file_{file}"):
            selected_files.add(file)
    if not selected_files:
        st.sidebar.warning("No file is ticked, so I'll only have Wikipedia and the calculator.")
else:
    st.sidebar.warning("Heyy you have to upload to get started!")

if st.sidebar.button("DUMP YOUR CHATS!"):
    st.session_state.messages = []
    st.rerun()

st.title("Derin made an ai assistant for you!!!")
st.caption("Ask about your files, or give me a statistics question to solve.")

if not os.environ.get("GEMINI_API_KEY"):
    st.error("Missing Gemini API Key. Please export your key in the terminal before running.")
    st.stop()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        show_extras(message)

if query := st.chat_input("Oya what's today's question"):
    with st.chat_message("user"):
        st.markdown(query)

    def search_notes(text):
        return library.search(text, embedder, reranker, files=selected_files) if library else []

    tutor = Tutor(genai.Client(), GEMINI_MODEL, search_notes, calculate, wikipedia_search)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Chill, Derin is working it out for you..."):
                answer = tutor.ask(query, st.session_state.messages[-4:])
        except Exception as error:
            st.error(f"API Error: {error}")
        else:
            reply = {"role": "assistant", "content": answer.text,
                     "steps": answer.steps, "sources": answer.sources}
            st.markdown(reply["content"])
            show_extras(reply)
            # Saved together, so a failed question never leaves a half turn behind.
            st.session_state.messages += [{"role": "user", "content": query}, reply]
