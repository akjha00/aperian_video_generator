"""Shared test set-up. Nothing here (or in any test) talks to Anthropic, Google or ElevenLabs:
- the Anthropic and Gemini clients are replaced by stand-ins (fake_claude.py) and ElevenLabs by silent clips;
- any network connection other than to this computer fails the test immediately;
- fake keys are set, so the app behaves as it does with real keys in .env."""
import pathlib
import socket
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(pathlib.Path(__file__).parent))

from studio import config, db  # noqa: E402
from studio.pipeline import voice as _voice  # noqa: E402

REAL_ELEVENLABS = _voice._elevenlabs   # the real request, for the tests that check it (with requests faked)

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
TED = FIXTURES / "ted.png"
KEIKO = FIXTURES / "keiko.png"

SPEECH = {"words_per_sec": 2.6}   # pace of the stand-in narration


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    real_connect = socket.socket.connect

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "::1", "localhost") and not isinstance(address, (str, bytes)):
            raise AssertionError(f"A test tried to reach the network ({address}). Tests must not call real APIs.")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)


def silent_mp3(seconds):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-t", f"{seconds:.3f}", "-c:a", "libmp3lame", "-f", "mp3", "pipe:1"],
                       capture_output=True, check=True)
    return r.stdout


@pytest.fixture(autouse=True)
def fake_services(monkeypatch, tmp_path):
    """Every test gets fake keys, stand-ins for both services and its own empty data folder."""
    import anthropic
    from fake_claude import FakeClaude
    from studio.pipeline import voice
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.setattr(config, "ELEVENLABS_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "HOSTED", False)     # as on your own computer: no sign-in, keys in .env
    monkeypatch.setattr(config, "PASSWORD", "")
    FakeClaude.calls = []
    monkeypatch.setattr(anthropic, "Anthropic", FakeClaude)
    from google import genai
    from fake_claude import FakeGemini
    FakeGemini.calls = []
    monkeypatch.setattr(genai, "Client", FakeGemini)
    monkeypatch.setattr(voice, "_elevenlabs", lambda text, prev, nxt, vid: (
        silent_mp3(max(0.3, len(text.split()) / SPEECH["words_per_sec"])), None))
    db.init()
    yield


@pytest.fixture
def fast_voice(monkeypatch):
    """Very fast narration, so rendered test videos are a few seconds long."""
    from studio.pipeline import voice
    monkeypatch.setitem(SPEECH, "words_per_sec", 40.0)
    monkeypatch.setattr(voice, "PAUSE", 0.2)
    monkeypatch.setattr(voice, "SECTION_PAUSE", 0.3)


def tone_mp3(path, seconds):
    """A short MP3 of noise, standing in for speech."""
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"anoisesrc=d={seconds}:a=0.2",
                    "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", str(path)], check=True)
    return path


def duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)
