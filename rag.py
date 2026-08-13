"""本地文档 RAG：读取 docs/ 下的 .txt/.md，BM25 检索。

不依赖外部向量库或嵌入模型，离线可用。中文分词优先用 jieba，
缺失时回退到正则切词。适合作为"知识库问答"的轻量实现。
"""

import math
import re
from pathlib import Path

try:
    import jieba

    jieba.setLogLevel(60)
    HAS_JIEBA = True
except ImportError:
    HAS_JIEBA = False

STOPWORDS = {
    "的",
    "了",
    "是",
    "在",
    "和",
    "与",
    "也",
    "都",
    "就",
    "而",
    "及",
    "或",
    "一个",
    "我们",
    "你们",
    "他们",
    "这",
    "那",
    "有",
    "要",
}

DEFAULT_K = 3
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
SUPPORTED_SUFFIXES = {".txt", ".md"}


def tokenize(text):
    if HAS_JIEBA:
        words = [w.strip().lower() for w in jieba.cut(text)]
    else:
        words = re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]", text.lower())
    tokens = [w for w in words if w and w not in STOPWORDS]
    # 补充 CJK 字符二元组，缓解中文分词不一致导致的漏召回
    cjk_seq = "".join(re.findall(r"[\u4e00-\u9fff]", text.lower()))
    tokens.extend(cjk_seq[i : i + 2] for i in range(len(cjk_seq) - 1))
    return tokens


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if text[start:end].strip():
            chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - overlap
    return chunks


class BM25Index:
    """极简 BM25 索引，内存中维护词频/文档频次。"""

    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = docs
        self.doc_tokens = [tokenize(d) for d in docs]
        self.doc_lengths = [len(t) for t in self.doc_tokens]
        avg = sum(self.doc_lengths) / len(self.doc_lengths) if self.doc_lengths else 0
        self.avgdl = avg or 1.0
        self.df = {}
        for tokens in self.doc_tokens:
            for token in set(tokens):
                self.df[token] = self.df.get(token, 0) + 1
        self.N = len(docs)
        self.k1 = k1
        self.b = b

    def _idf(self, term):
        n = self.df.get(term, 0)
        if n == 0:
            return 0.0
        return math.log(1 + (self.N - n + 0.5) / (n + 0.5))

    def search(self, query, k=DEFAULT_K):
        query_tokens = tokenize(query)
        if not query_tokens or not self.docs:
            return []
        scores = []
        for i, tokens in enumerate(self.doc_tokens):
            tf = {}
            for t in tokens:
                tf[t] = tf.get(t, 0) + 1
            dl = self.doc_lengths[i] or 1
            score = 0.0
            for t in set(query_tokens):
                if t in tf:
                    score += self._idf(t) * (
                        tf[t] * (self.k1 + 1)
                        / (tf[t] + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
                    )
            scores.append(score)
        ranked = sorted(range(len(self.docs)), key=lambda i: scores[i], reverse=True)
        results = [
            {"text": self.docs[i], "score": scores[i]}
            for i in ranked
            if scores[i] > 0
        ]
        return results[:k]


def load_docs(docs_dir):
    docs = []
    path = Path(docs_dir)
    if not path.exists():
        return docs
    for p in sorted(path.iterdir()):
        if p.suffix.lower() in SUPPORTED_SUFFIXES and p.is_file():
            try:
                text = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            docs.extend(chunk_text(text))
    return docs


def list_documents(docs_dir):
    path = Path(docs_dir)
    if not path.exists():
        return []
    result = []
    for p in sorted(path.iterdir()):
        if p.suffix.lower() in SUPPORTED_SUFFIXES and p.is_file():
            try:
                text = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = ""
            result.append({"filename": p.name, "chunks": len(chunk_text(text))})
    return result


def build_index(docs_dir):
    return BM25Index(load_docs(docs_dir))


def search(index, query, k=DEFAULT_K):
    """模块级检索入口，index 为 None 时安全返回空列表。"""
    if index is None:
        return []
    return index.search(query, k)


def add_document(docs_dir, filename, content):
    """写入一个新文档并重建索引，返回新索引。"""
    path = Path(docs_dir)
    path.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name  # 防路径穿越
    (path / safe_name).write_text(content, encoding="utf-8")
    return build_index(docs_dir)
