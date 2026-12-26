import numpy as np
import pytest

from retrieval import Embedder, Library, pack, unpack
from tests.fakes import FakeClient


def chunk(course, filename, text):
    return {"text": text, "metadata": {"course": course, "filename": filename, "page": 1}}


def test_unticked_files_cannot_crowd_out_the_answer():
    noise = [chunk("A", "big.pdf", f"sign test sign test {i}") for i in range(60)]
    library = Library(noise + [chunk("B", "mine.pdf", "the sign test rule")])
    found = library.only({"B / mine.pdf"}).search("sign test")
    assert [c["metadata"]["filename"] for c in found] == ["mine.pdf"]


def test_empty_library_and_no_match():
    assert Library([]).search("hello") == []
    assert Library([chunk("A", "a.pdf", "hello")]).search("goodbye") == []


def test_meaning_finds_what_words_miss():
    chunks = [chunk("A", "a", "alpha"), chunk("A", "b", "beta")]
    library = Library(chunks, [np.array([127, 0], "int8"), np.array([0, 127], "int8")])
    assert library.search("zzz", np.array([1, 100], "int8"))[0]["text"] == "beta"


def test_adding_libraries_changes_neither():
    one, two = Library([chunk("A", "a", "x")]), Library([chunk("B", "b", "y")])
    assert len((one + two).chunks) == 2 and len(one.chunks) == 1


def test_vectors_survive_the_trip_to_the_browser():
    vector = Embedder(FakeClient([])).query("hello world")
    assert (unpack(pack(vector)) == vector).all()
    with pytest.raises(ValueError):
        unpack("AAAA")
