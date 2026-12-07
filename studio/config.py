"""Settings, read from environment variables (or a .env file next to run.py)."""
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_dotenv():
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")

ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
# Default: the narration voice the client chose for the product. Set ELEVENLABS_VOICE_ID in .env to use another.
DEFAULT_VOICE_ID = "umanVmw5KXdXCflmFv3k"
# The earlier .env.example filled in "George" (JBFqnCBsd6RMkjVDRZzb); an .env copied from it gets the new voice too.
_OLD_EXAMPLE_VOICE = "JBFqnCBsd6RMkjVDRZzb"
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
if ELEVENLABS_VOICE_ID in ("", _OLD_EXAMPLE_VOICE):
    ELEVENLABS_VOICE_ID = DEFAULT_VOICE_ID
ELEVENLABS_MODEL = os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")

DATA_DIR = pathlib.Path(os.environ.get("STUDIO_DATA_DIR", ROOT / "data")).resolve()
SECRET_KEY = os.environ.get("STUDIO_SECRET_KEY", "dev-only-change-me")

# Demo mode switches on per service when its key is missing.
MOCK_CLAUDE = not ANTHROPIC_API_KEY or os.environ.get("STUDIO_MOCK_CLAUDE") == "1"
MOCK_VOICE = not ELEVENLABS_API_KEY or os.environ.get("STUDIO_MOCK_VOICE") == "1"

DIMS = [("Independent", "Interdependent"), ("Egalitarianism", "Status"), ("Risk", "Certainty"),
        ("Direct", "Indirect"), ("Task", "Relationship")]
