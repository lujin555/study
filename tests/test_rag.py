from rag import BM25Index, add_document, build_index, chunk_text, tokenize


def test_chunk_text_splits_long_text():
    text = "字" * 1200
    chunks = chunk_text(text, size=500, overlap=50)
    assert len(chunks) == 3
    assert all(len(c) <= 500 for c in chunks)


def test_chunk_text_keeps_short_text_whole():
    text = "这是一段很短的文字。"
    assert chunk_text(text, size=500) == [text]


def test_tokenize_handles_chinese():
    tokens = tokenize("如何使用 Python 读取文件？")
    assert "python" in tokens
    assert "读取" in tokens


def test_bm25_ranks_relevant_doc_first():
    docs = [
        "篮球训练：每天练习运球、投篮和上篮。",
        "跑步训练：每周练习三次，保持心肺功能。",
        "今天的天气很好，适合出门散步。",
    ]
    index = BM25Index(docs)
    results = index.search("投篮训练方法", k=2)
    assert results[0]["text"] == docs[0]
    assert results[0]["score"] > results[1]["score"]


def test_build_index_from_directory(tmp_path):
    (tmp_path / "a.txt").write_text("篮球训练与投篮技巧。", encoding="utf-8")
    (tmp_path / "b.md").write_text("Python 编程入门。", encoding="utf-8")
    index = build_index(tmp_path)
    results = index.search("投篮", k=1)
    assert results[0]["text"].startswith("篮球")


def test_add_document_and_reindex(tmp_path):
    index = build_index(tmp_path)
    index = add_document(tmp_path, "note.txt", "围棋是一种古老的策略游戏。")
    results = index.search("围棋", k=1)
    assert results[0]["text"] == "围棋是一种古老的策略游戏。"
