from retrieval import Library
from tests.fakes import FakeEmbedder, FakeReranker


def chunk(course, filename, text):
    return {"text": text, "metadata": {"course": course, "filename": filename, "page": 1}}


def test_unticked_files_cannot_crowd_out_the_answer():
    noise = [chunk("A", "big.pdf", f"sign test sign test {i}") for i in range(60)]
    library = Library.build(noise + [chunk("B", "mine.pdf", "the sign test rule")], FakeEmbedder())
    found = library.search("sign test", FakeEmbedder(), FakeReranker(), files={"B / mine.pdf"})
    assert [c["metadata"]["filename"] for c, _ in found] == ["mine.pdf"]


def test_no_files_ticked_finds_nothing():
    library = Library.build([chunk("A", "a.pdf", "hello")], FakeEmbedder())
    assert library.search("hello", FakeEmbedder(), FakeReranker(), files=set()) == []


def test_adding_uploads_does_not_change_the_shared_library():
    shared = Library.build([chunk("A", "a.pdf", "hello")], FakeEmbedder())
    mine = shared.plus(Library.build([chunk("Your uploads", "a.pdf", "secret")], FakeEmbedder()))
    assert shared.files == ["A / a.pdf"]
    assert mine.files == ["A / a.pdf", "Your uploads / a.pdf"]
