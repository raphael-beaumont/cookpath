"""Optional on-device generation. No model output is used as a quantity or a plan."""

import atexit
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from threading import Lock

MODEL = Path(os.environ.get("COOKPATH_MODEL", Path(__file__).with_name("qwen.gguf")))
DIGEST = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
lock = Lock()
instance = None
failed = False


def available():
    return MODEL.is_file() and not failed


def load():
    global instance
    if instance is None:
        from llama_cpp import Llama

        with MODEL.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != DIGEST:
                raise ValueError("Unexpected model checksum")
        instance = Llama(
            model_path=str(MODEL),
            n_ctx=1024,
            n_threads=min(4, os.cpu_count() or 2),
            verbose=False,
            seed=7,
        )
    return instance


def supported(text, source):
    """Conservative lexical guard, NOT an entailment or food safety check."""
    # Allow exact source sentences or a conjunction of them, in order.
    # This blocks causal rewrites such as "X because Y" for unrelated facts.
    sentences = source.lower().rstrip(".").split(". ")
    allowed = {s + "." for s in sentences}
    allowed.add(", and ".join(sentences) + ".")
    allowed.add(" and ".join(sentences) + ".")
    return text.lower() in allowed and not re.search(r"\d", text)


def explain(q, note):
    global failed
    if not available():
        return note, "source"
    try:
        with lock:
            if failed:
                return note, "source"
            model = load()
            # Grammar restricts decoding to sentences or grounded combinations.
            # No arbitrary claim, tool call, or recipe change can be decoded.
            from llama_cpp import LlamaGrammar

            sentences = note.rstrip(".").split(". ")
            options = [sentence + "." for sentence in sentences]
            if len(sentences) == 2:
                options.append(
                    sentences[0]
                    + ", and "
                    + sentences[1][0].lower()
                    + sentences[1][1:]
                    + "."
                )
            grammar = LlamaGrammar.from_string(
                "root ::= "
                + " | ".join(
                    json.dumps(option, ensure_ascii=False) for option in options
                ),
                verbose=False,
            )
            result = model.create_chat_completion(
                messages=[
                    {
                        "role": "system",
                        "content": "Answer the question with the most relevant complete sentence from the reference. Combine sentences only when necessary.",
                    },
                    {"role": "user", "content": f"Reference: {note}\nQuestion: {q}"},
                ],
                grammar=grammar,
                temperature=0,
                max_tokens=64,
            )
            answer = result["choices"][0]["message"]["content"].strip()
            # Preserve an explicit subject when the model picks a less useful sentence.
            anchors = {
                "clump",
                "starch",
                "heat",
                "aroma",
                "dilut",
                "absorb",
                "thicken",
                "watery",
            }
            required = [w for w in anchors if w in q.lower() and w in note.lower()]
            if supported(answer, note) and all(w in answer.lower() for w in required):
                return answer, "qwen"
            return note, "guard"
    except Exception:
        logging.warning(
            "Local model unavailable. Switching to source text.", exc_info=True
        )
        failed = True
        return note, "source"


@atexit.register
def close_model():
    """Release native resources before the Python runtime unloads llama.cpp."""
    global instance
    if instance is not None:
        instance.close()
        instance = None


def select_tool(question, context, choices):
    """Choose one typed tool by constrained decoding, with no filesystem/network tools."""
    global failed
    if not available() or len(choices) < 2:
        return None
    aliases = {
        "measure": "calculator",
        "fix_thin": "watery",
        "fix_thick": "sticky",
        "reference": "search",
        "inspect": "inspect",
    }
    allowed = {aliases[k]: k for k in choices}
    prompt = """Route an issue for a cooking app. Choose one tool. Only output its name.
calculator: calculate a measurement or number first
search: look up cooking advice
inspect: check the cooking step
watery: correct excess liquid or a thin texture
sticky: loosen a thick dry mixture
Examples:
I put 100ml in the sauce -> calculator
The sauce is too runny -> watery
My oats are too thick -> sticky
I doubled the water -> calculator
Too much milk -> watery
Dry and stiff -> sticky"""
    try:
        from llama_cpp import LlamaGrammar

        with lock:
            if failed:
                return None
            model = load()
            grammar = LlamaGrammar.from_string(
                "root ::= " + " | ".join(json.dumps(k) for k in allowed), verbose=False
            )
            result = model(
                f"<|im_start|>system\n{prompt}<|im_end|>\n<|im_start|>user\n{context}\n{question} -><|im_end|>\n<|im_start|>assistant\n",
                grammar=grammar,
                temperature=0,
                max_tokens=6,
            )
            return allowed.get(result["choices"][0]["text"].strip())
    except Exception:
        logging.exception("Tool selector unavailable, using deterministic fallback.")
        failed = True
        return None
