"""Phase 5b/5c: chunk embeddings.

Primary backend: bge-m3 via ONNX (local, on-device).
Dev fallback: deterministic hash embedder for plumbing tests. Never
ship advice on hash embeddings; they exist only to exercise the pipes.
"""
import hashlib

from app.core import config

EMBED_DIM_ONNX = 1024
EMBED_DIM_HASH = 256
MAX_LEN = 512

_session = None
_tokenizer = None


def bge_model_dir():
    return config.LITIGATION_DATA_DIR / "models" / "bge-m3-onnx"


def _model_file():
    d = bge_model_dir()
    if not d.exists():
        return None
    hits = sorted(d.rglob("*.onnx"))
    return hits[0] if hits else None


def _tokenizer_file():
    d = bge_model_dir()
    if not d.exists():
        return None
    hits = sorted(d.rglob("tokenizer.json"))
    return hits[0] if hits else None


def backend() -> str:
    return "onnx" if (_model_file() and _tokenizer_file()) else "hash"


def embed_texts(texts: list, force_hash: bool = False):
    """Returns (list of vectors, backend name)."""
    if not force_hash and backend() == "onnx":
        return _onnx_embed(texts), "onnx"
    return _hash_embed(texts, EMBED_DIM_HASH), "hash"


def _hash_embed(texts: list, dim: int) -> list:
    """Deterministic token-hash embeddings (dev/test only)."""
    vecs = []
    for text in texts:
        v = [0.0] * dim
        for token in text.lower().split():
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            v[h % dim] += 1.0
        norm = sum(x * x for x in v) ** 0.5 or 1.0
        vecs.append([x / norm for x in v])
    return vecs


def _load_onnx():
    global _session, _tokenizer
    if _session is None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model = _model_file()
        _tokenizer = Tokenizer.from_file(str(_tokenizer_file()))
        _tokenizer.enable_truncation(max_length=MAX_LEN)
        _tokenizer.enable_padding()
        opts = ort.SessionOptions()
        _session = ort.InferenceSession(
            str(model), sess_options=opts, providers=["CPUExecutionProvider"]
        )
    return _session, _tokenizer


def _onnx_embed(texts: list) -> list:
    import numpy as np

    sess, tok = _load_onnx()
    encs = tok.encode_batch(texts)
    ids = np.array([e.ids for e in encs], dtype=np.int64)
    mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
    out = sess.run(None, {"input_ids": ids, "attention_mask": mask})[0]
    cls = out[:, 0, :].astype("float32")
    norms = np.linalg.norm(cls, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (cls / norms).tolist()


def download_bge_m3_onnx():
    """Pull ONNX + tokenizer into ~/litigation_data/models (~1-2 GB)."""
    from huggingface_hub import snapshot_download

    d = bge_model_dir()
    d.mkdir(parents=True, exist_ok=True)
    return snapshot_download(
        "BAAI/bge-m3",
        allow_patterns=["onnx/*", "tokenizer.json", "tokenizer_config.json",
                        "sentencepiece*", "special_tokens_map.json"],
        local_dir=d,
    )
