"""BM25 tokenizer and ranking."""

from nivaran.indexing.bm25_index import BM25Index, tokenize
from nivaran.types import Chunk


def test_tokenizer_splits_camel_and_snake():
    toks = tokenize("parseHTTPResponse get_user_name")
    for t in ("parsehttpresponse", "parse", "http", "response", "get_user_name", "get",
              "user", "name"):
        assert t in toks


def test_tokenizer_drops_keywords_and_short_tokens():
    toks = tokenize("def f(self, x): return None if x else True")
    assert "def" not in toks and "self" not in toks and "return" not in toks
    assert "f" not in toks and "x" not in toks


def _chunk(name, src):
    return Chunk(f"m.py::{name}", "m.py", name, "function", 1, 2, src)


def test_correct_chunk_ranks_first():
    chunks = [_chunk("load_config", "def load_config(path):\n    return read_yaml(path)"),
              _chunk("compute_total", "def compute_total(items):\n    return sum(items)"),
              _chunk("send_email", "def send_email(to):\n    smtp.send(to)")]
    hits = BM25Index.build(chunks).search("total of items is wrong", 3)
    assert hits[0].chunk.qualname == "compute_total"
    assert hits[0].rank == 1 and hits[0].sources == ["bm25"]
