from app.ingest import chunk_text


def test_short_text_is_one_chunk():
    assert chunk_text("hello world " * 5, 1000, 150) == [("hello world " * 5).strip()]


def test_long_text_is_split_with_overlap():
    text = ". ".join(f"Sentence number {i} about retrieval augmented generation" for i in range(200))
    chunks = chunk_text(text, 500, 100)
    assert len(chunks) > 3
    assert all(len(c) <= 500 for c in chunks)


def test_empty_text():
    assert chunk_text("   ", 1000, 150) == []
