"""One-time verified download from the official Qwen repository."""

import hashlib
import sys
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_model import DIGEST, MODEL

url = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"
if __name__ == "__main__":
    if MODEL.exists():
        with MODEL.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == DIGEST:
                print("Model verified.")
                sys.exit(0)
        sys.exit("Existing file has an unexpected digest. Move it before retrying.")
    tmp = MODEL.with_suffix(".part")
    h = hashlib.sha256()
    with urlopen(url, timeout=90) as response, tmp.open("wb") as out:
        while block := response.read(1024**2):
            h.update(block)
            out.write(block)
            print(f"\rDownloaded {out.tell() / 1e6:.1f} / 491.4 MB", end="", flush=True)
    if h.hexdigest() != DIGEST:
        sys.exit("Model failed verification. Not installed.")
    tmp.replace(MODEL)
    print("\nVerified Qwen 2.5 0.5B Instruct.")
