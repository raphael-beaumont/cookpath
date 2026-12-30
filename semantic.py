"""CPU MiniLM sentence embeddings. Weights and tokenizer live outside Git."""

import hashlib
import logging
import os
from pathlib import Path
from threading import Lock
from urllib.request import urlopen

BASE = Path(__file__).resolve().parent / "models"
URL = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/"
ASSETS = {
    "model.onnx": (
        "onnx/model.onnx",
        "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
}


def valid(path, expected):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == expected


def install():
    BASE.mkdir(exist_ok=True)
    for filename, (remote, digest) in ASSETS.items():
        dest = BASE / filename
        if dest.exists():
            if not valid(dest, digest):
                raise ValueError("Move the invalid file before retrying: " + str(dest))
            continue
        part = dest.with_suffix(".part")
        print("Downloading MiniLM", filename, flush=True)
        with urlopen(URL + remote, timeout=90) as r, part.open("wb") as f:
            while data := r.read(1024**2):
                f.write(data)
        if not valid(part, digest):
            raise ValueError("Integrity check failed")
        part.replace(dest)
    print("Verified encoder files.")


class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, (_, digest) in ASSETS.items():
            if not valid(BASE / name, digest):
                raise ValueError("Invalid model file")
        self.tokenizer = Tokenizer.from_file(str(BASE / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        config = ort.SessionOptions()
        config.intra_op_num_threads = 2
        config.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(BASE / "model.onnx"), config, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        import numpy as np

        enc = self.tokenizer.encode_batch(texts)
        ids = np.asarray([s.ids for s in enc], dtype=np.int64)
        mask = np.asarray([s.attention_mask for s in enc], dtype=np.int64)
        outputs = self.session.run(
            None,
            dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids)),
        )[0]
        weights = mask[..., None].astype("float32")
        pooled = (outputs * weights).sum(1) / np.maximum(weights.sum(1), 1)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)


_lock = Lock()
_instance = None
_failed = False


def encoder():
    global _instance, _failed
    if _failed or os.environ.get("COOKPATH_NO_EMBEDDINGS") == "1":
        return None
    if _instance is not None:
        return _instance
    if not all((BASE / k).exists() for k in ASSETS):
        return None
    with _lock:
        if _instance is None and not _failed:
            try:
                _instance = Encoder()
            except Exception:
                logging.exception("Could not initialise MiniLM, using keyword search.")
                _failed = True
    return _instance


if __name__ == "__main__":
    install()
