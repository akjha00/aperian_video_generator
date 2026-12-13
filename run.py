"""Start Team Video Studio: python run.py, then open http://localhost:5050"""
import os
import shutil
import sys

if sys.version_info < (3, 10):
    sys.exit(f"Team Video Studio needs Python 3.10 or newer; this is Python {sys.version.split()[0]}.\n"
             "On a Mac: brew install python@3.12, then make the virtual environment again with\n"
             "  rm -rf .venv && python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt")
missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
if missing:
    sys.exit("Team Video Studio needs ffmpeg, which isn't installed. On a Mac: brew install ffmpeg")
try:
    import flask, anthropic, PIL, requests  # noqa: F401
    from google import genai  # noqa: F401
except ImportError as e:
    sys.exit(f"A package is missing ({e.name}). Run: pip install -r requirements.txt")

from studio.app import create_app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    print(f"\n  Team Video Studio is running at http://localhost:{port}\n")
    create_app().run(host="127.0.0.1", port=port, debug=False, threaded=True)
