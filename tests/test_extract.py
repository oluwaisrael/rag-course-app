import io

from docx import Document

from extract import chunk_text_recursively, extract_and_chunk_all, read_file


def test_chunks_respect_size_and_lose_nothing():
    words = [f"word{i}" for i in range(2000)]
    chunks = chunk_text_recursively(" ".join(words))
    assert all(len(chunk) <= 1200 for chunk in chunks)
    assert set(words) <= set(" ".join(chunks).split())


def test_text_without_spaces_is_still_split():
    assert all(len(c) <= 1200 for c in chunk_text_recursively("x" * 5000))


def test_short_paragraphs_stay_together():
    assert chunk_text_recursively("One.\n\nTwo.") == ["One.\nTwo."]


def test_docx_text_and_tables_are_read():
    document, file = Document(), io.BytesIO()
    document.add_paragraph("The sign test")
    document.add_table(1, 2).rows[0].cells[1].text = "in a table"
    document.save(file)
    file.seek(0)
    text = read_file(file, "notes.docx", "STA323")[0]["text"]
    assert "sign test" in text and "in a table" in text


def test_every_course_file_in_the_repo_is_read():
    chunks = extract_and_chunk_all()
    names = {c["metadata"]["filename"].rsplit(".", 1)[1] for c in chunks}
    assert names == {"pdf", "docx", "md"}
    assert all((c["metadata"]["page"] is not None) == c["metadata"]["filename"].endswith("pdf")
               for c in chunks)


def test_pdf_words_are_not_glued_together():
    text = " ".join(c["text"] for c in extract_and_chunk_all())
    assert "The Insurance Market" in text and "TheInsuranceMarket" not in text
