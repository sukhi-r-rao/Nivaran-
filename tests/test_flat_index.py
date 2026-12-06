"""NumPy inner-product index (FAISS fallback) and index save/load."""

import numpy as np

from nivaran.indexing.vector_index import NumpyFlatIP, load_index, save_index


def test_numpy_flat_ip_matches_exact_search(tmp_path):
    rng = np.random.default_rng(0)
    vecs = rng.normal(size=(50, 8)).astype("float32")
    q = rng.normal(size=(1, 8)).astype("float32")
    idx = NumpyFlatIP(8)
    idx.add(vecs)
    scores, ids = idx.search(q, 5)
    expected = np.argsort(-(q @ vecs.T)[0])[:5]
    assert ids[0].tolist() == expected.tolist()
    assert np.allclose(scores[0], (q @ vecs.T)[0][expected])

    path = tmp_path / "v.npy"
    save_index(idx, path)
    again = load_index(path)
    assert again.search(q, 5)[1].tolist() == ids.tolist()
