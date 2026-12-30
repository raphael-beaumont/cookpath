"""Windows, macOS and Linux launcher. Use a private virtual environment."""

import os
import pathlib
import subprocess
import sys
import threading
import venv
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent
os.chdir(ROOT)


def setup():
    if sys.version_info < (3, 12):
        sys.exit("Please install Python 3.12 or newer.")
    folder = ROOT / ".venv"
    py = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        print("Creating a local Python environment…")
        venv.create(folder, with_pip=True)

    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env["PYTHONUTF8"] = "1"
    ai_ready = False

    def run(*cmd):
        subprocess.run([str(py), *cmd], check=True, env=env)

    if not (folder / "ready-v1").exists():
        run("-m", "pip", "install", "-r", "requirements.txt")
        (folder / "ready-v1").touch()
    if "--ai" in sys.argv or "--search" in sys.argv:
        try:
            if not (folder / "encoder-v2").exists():
                run(
                    "-m",
                    "pip",
                    "install",
                    "--only-binary=:all:",
                    "-r",
                    "requirements-embeddings.txt",
                )
                run("-c", "import onnxruntime, tokenizers")
                (folder / "encoder-v2").touch()
            run("semantic.py")
        except subprocess.CalledProcessError:
            print("Encoder installation failed. Using keyword retrieval.")
            env["COOKPATH_NO_EMBEDDINGS"] = "1"
    else:
        env["COOKPATH_NO_EMBEDDINGS"] = "1"
    if "--ai" in sys.argv:
        try:
            if not (folder / "model-v1").exists():
                run(
                    "-m",
                    "pip",
                    "install",
                    "--only-binary=:all:",
                    "llama-cpp-python==0.3.38",
                    "--extra-index-url",
                    "https://abetlen.github.io/llama-cpp-python/whl/cpu",
                )
                run("-c", "import llama_cpp")
                (folder / "model-v1").touch()
            run("tools/get_model.py")
            ai_ready = True
        except subprocess.CalledProcessError:
            print("Local model setup failed. Opening with search and rules.")
    if not ai_ready:
        env["COOKPATH_MODEL"] = str(folder / "disabled")
    threading.Timer(1.6, webbrowser.open, args=("http://127.0.0.1:8765",)).start()
    print(
        "Keep this window open. Visit http://127.0.0.1:8765 if the browser does not open."
    )
    subprocess.run([str(py), "app.py"], env=env, check=True)


if __name__ == "__main__":
    try:
        setup()
    except KeyboardInterrupt:
        pass
