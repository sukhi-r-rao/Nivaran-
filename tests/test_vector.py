"""Vector index (needs the embedding model: marked slow)."""

import pytest

from nivaran.indexing.vector_index import VectorIndex
from nivaran.types import Chunk

pytestmark = pytest.mark.slow


def test_correct_chunk_ranks_first():
    chunks = [Chunk("m.py::read_file", "m.py", "read_file", "function", 1, 2,
                    "def read_file(path):\n    return open(path).read()"),
              Chunk("m.py::fibonacci", "m.py", "fibonacci", "function", 3, 6,
                    "def fibonacci(n):\n    a, b = 0, 1\n    for _ in range(n):\n"
                    "        a, b = b, a + b\n    return a")]
    hits = VectorIndex.build(chunks).search("compute the n-th Fibonacci number", 2)
    assert hits[0].chunk.qualname == "fibonacci"
