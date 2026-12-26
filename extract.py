"""Reads course files (PDF, Word, Markdown, text) and cuts them into chunks."""

import os
import re

import pdfplumber
from docx import Document
from docx.table import Table

from config import MAX_CHUNKS

SUPPORTED = (".pdf", ".docx", ".md", ".txt")


def _split_long(text, size):
    """Break text that is too long: by sentence, then by word, then anywhere."""
    for pattern in (r"(?<=[.!?])\s+", r"\s+"):
        pieces = [p for p in re.split(pattern, text) if p]
        if len(pieces) > 1:
            return [part for piece in pieces
                    for part in ([piece] if len(piece) <= size else _split_long(piece, size))]
    return [text[i:i + size] for i in range(0, len(text), size)]


def chunk_text_recursively(text, max_chunk_size=1200, overlap=200):
    """Keep paragraphs, then sentences, whole where they fit in a chunk."""
    room = max_chunk_size - overlap - 1
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if paragraph:
            pieces += [paragraph] if len(paragraph) <= room else _split_long(paragraph, room)

    chunks, current = [], ""
    for piece in pieces:
        if current and len(current) + len(piece) + 1 > max_chunk_size:
            chunks.append(current)
            tail = current[-overlap:] if overlap else ""
            current = tail.split(" ", 1)[1] if " " in tail else ""
        current = f"{current}\n{piece}".strip()
    if current:
        chunks.append(current)
    return chunks


def _read_docx(source):
    parts = []
    for block in Document(source).iter_inner_content():
        if isinstance(block, Table):
            parts += [" | ".join(cell.text for cell in row.cells) for row in block.rows]
        else:
            parts.append(block.text)
    return "\n\n".join(parts)


def read_file(source, filename, course):
    """
    `source` is a path or an open binary file. Returns a list of chunks.
    Only PDFs have real page numbers, so `page` is None for everything else.
    """
    extension = os.path.splitext(filename)[1].lower()
    if extension == ".pdf":
        with pdfplumber.open(source) as pdf:
            pages = [(number, page.extract_text(x_tolerance_ratio=0.15) or "")
                     for number, page in enumerate(pdf.pages, start=1)]
    elif extension == ".docx":
        pages = [(None, _read_docx(source))]
    elif extension in (".md", ".txt"):
        if hasattr(source, "read"):
            raw = source.read()
        else:
            with open(source, "rb") as file:
                raw = file.read()
        pages = [(None, raw.decode("utf-8", errors="replace"))]
    else:
        raise ValueError(f"{extension or 'this file type'} is not supported")

    return [
        {"text": chunk, "metadata": {"course": course, "filename": filename, "page": page}}
        for page, text in pages for chunk in chunk_text_recursively(text)
    ]


def extract_and_chunk_all(base_dir="data"):
    """Read every supported file in data/<COURSE>/."""
    chunks = []
    if not os.path.isdir(base_dir):
        return chunks
    for course in sorted(os.listdir(base_dir)):
        folder = os.path.join(base_dir, course)
        if not os.path.isdir(folder):
            continue
        for filename in sorted(os.listdir(folder)):
            if not filename.lower().endswith(SUPPORTED):
                continue
            try:
                chunks += read_file(os.path.join(folder, filename), filename, course)
            except Exception as error:  # one bad file should not stop the app
                print(f"Error reading {filename}: {error}")
    if len(chunks) > MAX_CHUNKS:
        print(f"Only the first {MAX_CHUNKS} of {len(chunks)} chunks were kept.")
    return chunks[:MAX_CHUNKS]


def file_id(chunk):
    """Two courses can both have 'lecture1.pdf', so the course is included."""
    meta = chunk["metadata"]
    return f"{meta['course']} / {meta['filename']}"


def describe(chunk):
    page = chunk["metadata"]["page"]
    return file_id(chunk) + (f", page {page}" if page else "")
