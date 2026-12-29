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

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")
# Default Gemini model. Set GEMINI_MODEL in .env to use another without a new build.
DEFAULT_GEMINI_MODEL = "gemini-4-carbon"
# gemini-4-argon is closed to new API users (Google points them to gemini-4-carbon); an .env copied from the earlier
# .env.example names it, so that also gets the new default.
_RETIRED_GEMINI = {"gemini-4-argon"}


def gemini_model(value):
    value = (value or "").strip()
    return DEFAULT_GEMINI_MODEL if not value or value in _RETIRED_GEMINI else value


GEMINI_MODEL = gemini_model(os.environ.get("GEMINI_MODEL"))

# The AI that reads screenshots and writes scripts. Chosen on the Settings page (kept in data/settings.json,
# which holds no keys); AI_PROVIDER in .env sets the starting choice.
PROVIDERS = {"claude": "Claude", "gemini": "Gemini"}

ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
# Default: the narration voice the client chose for the product. Set ELEVENLABS_VOICE_ID in .env to use another.
DEFAULT_VOICE_ID = "umanVmw5KXdXCflmFv3k"
# The earlier .env.example filled in "George" (JBFqnCBsd6RMkjVDRZzb); an .env copied from it gets the new voice too.
_OLD_EXAMPLE_VOICE = "JBFqnCBsd6RMkjVDRZzb"
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
if ELEVENLABS_VOICE_ID in ("", _OLD_EXAMPLE_VOICE):
    ELEVENLABS_VOICE_ID = DEFAULT_VOICE_ID
# The narration models offered in Settings. v4 is ElevenLabs' most natural one (their advice for video narration).
DEFAULT_VOICE_MODEL = "eleven_v4"
VOICE_MODELS = {"eleven_v4": "Eleven v4 (most natural)", "eleven_multilingual_v2": "Multilingual v2 (older, steadier)"}
# The earlier .env.example filled in multilingual v2, so an .env copied from it gets the new default too. To go back
# to v2, choose it in Settings. Any other model named in .env is used, and offered in Settings.
ELEVENLABS_MODEL = os.environ.get("ELEVENLABS_MODEL", "").strip()
if ELEVENLABS_MODEL in ("", "eleven_multilingual_v2"):
    ELEVENLABS_MODEL = DEFAULT_VOICE_MODEL

DATA_DIR = pathlib.Path(os.environ.get("STUDIO_DATA_DIR", ROOT / "data")).resolve()

# Hosted on Render (Render sets RENDER=true) or another server (STUDIO_HOSTED=1): keys live in the host's
# environment settings instead of .env, and a password is required.
HOSTED = bool(os.environ.get("RENDER") or os.environ.get("STUDIO_HOSTED"))
# The shared sign-in password. Empty on your own computer = no sign-in. On a server it must be set.
PASSWORD = os.environ.get("STUDIO_PASSWORD", "")


def _secret_key():
    """STUDIO_SECRET_KEY, or a random key made once and kept in the data folder (so sign-ins survive restarts)."""
    key = os.environ.get("STUDIO_SECRET_KEY", "").strip()
    if key and key != "change-me":
        return key
    import secrets
    path = DATA_DIR / ".secret_key"
    try:
        saved = path.read_text().strip()
        if saved:
            return saved
    except OSError:
        pass
    key = secrets.token_hex(32)
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(key)
    except OSError:
        pass
    return key


SECRET_KEY = _secret_key()


def where_keys_go(key_name="the key"):
    """How to add a missing key, for wherever the app is running."""
    if HOSTED:
        return ("On Render, open this service, go to Environment, add " + key_name +
                " and save; the app restarts by itself with the new key.")
    return ("Open the .env file in the team-video-studio folder, add " + key_name +
            ", then stop the app (Ctrl+C) and start it again.")


def keys_place():
    return "the Render environment settings" if HOSTED else "the .env file"


def _settings_path():
    return DATA_DIR / "settings.json"


def _read_settings():
    import json
    try:
        data = json.loads(_settings_path().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_setting(name, value):
    import json
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**_read_settings(), name: value}, indent=1))


def ai_provider():
    """'claude' or 'gemini'."""
    choice = _read_settings().get("ai") or os.environ.get("AI_PROVIDER", "claude").strip().lower()
    return choice if choice in PROVIDERS else "claude"


def set_ai_provider(choice):
    if choice not in PROVIDERS:
        raise ValueError(choice)
    _save_setting("ai", choice)


# Narration controls: name -> (lowest, highest, starting value), in the units ElevenLabs' website shows.
# The starting values are ElevenLabs' own defaults.
VOICE_CONTROLS = {"stability": (0, 100, 50), "similarity": (0, 100, 75), "style": (0, 100, 0), "speed": (0.7, 1.2, 1.0)}


def voice_models():
    """The models offered in Settings, including one named in .env."""
    return {**VOICE_MODELS, ELEVENLABS_MODEL: VOICE_MODELS.get(ELEVENLABS_MODEL, ELEVENLABS_MODEL)}


def _clean_voice(raw):
    raw = raw if isinstance(raw, dict) else {}
    out = {"model": raw.get("model") if raw.get("model") in voice_models() else ELEVENLABS_MODEL,
           "custom": bool(raw.get("custom")), "boost": bool(raw.get("boost", True))}
    for name, (low, high, start) in VOICE_CONTROLS.items():
        try:
            value = float(raw.get(name, start))
        except (TypeError, ValueError):
            value = start
        out[name] = round(min(high, max(low, value)), 2) if value == value else start   # value != value: "nan"
    return out


def voice_prefs():
    """The narration choices made in Settings. custom=False means: use the settings saved with the voice in
    ElevenLabs."""
    return _clean_voice(_read_settings().get("voice"))


def set_voice_prefs(raw):
    _save_setting("voice", _clean_voice(raw))


def ai_name():
    return PROVIDERS[ai_provider()]


def ai_key_name(provider=None):
    return "GEMINI_API_KEY" if (provider or ai_provider()) == "gemini" else "ANTHROPIC_API_KEY"


def has_key(name):
    return bool({"ANTHROPIC_API_KEY": ANTHROPIC_API_KEY, "GEMINI_API_KEY": GEMINI_API_KEY,
                 "ELEVENLABS_API_KEY": ELEVENLABS_API_KEY}.get(name))



class MissingKey(Exception):
    """A key the app needs is missing; the message is shown to the person as it is."""


class SetupProblem(MissingKey):
    """Something in .env needs changing (for example a model the AI service no longer offers); shown as it is."""


def missing_keys(voice=True):
    """Names of the keys that are still empty: the key for the AI chosen in Settings, and ElevenLabs.
    There is no demo mode."""
    out = []
    if not has_key(ai_key_name()):
        out.append(ai_key_name())
    if voice and not ELEVENLABS_API_KEY:
        out.append("ELEVENLABS_API_KEY")
    return out


def require_keys(voice=True):
    missing = missing_keys(voice)
    if missing:
        raise MissingKey("The app can't make videos yet because " + " and ".join(missing) +
                         (" is" if len(missing) == 1 else " are") + f" missing from {keys_place()}. "
                         + where_keys_go())

DIMS = [("Independent", "Interdependent"), ("Egalitarianism", "Status"), ("Risk", "Certainty"),
        ("Direct", "Indirect"), ("Task", "Relationship")]

# The advice topics the client offers in the pull-downs (individual and team leader videos), in their order.
ADVICE_TOPICS = ["Building Trust", "Obtaining Input", "Giving Feedback", "Persuading", "Managing Meetings",
                 "Innovating", "Delegating Tasks"]


def pick_topics(chosen, limit):
    """The topics ticked in a pull-down, in the client's order, at most `limit`. Unknown values are dropped."""
    want = {" ".join(str(c).split()).lower() for c in chosen or []}
    return [t for t in ADVICE_TOPICS if t.lower() in want][:limit]
