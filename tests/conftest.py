"""Shared test set-up. Nothing here (or in any test) talks to Anthropic or ElevenLabs:
- both services are forced into demo mode, whatever is in your .env;
- any network connection other than to this computer fails the test immediately;
- tests that exercise the real API code paths replace the clients with fakes."""
import os
import pathlib
import socket
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["STUDIO_MOCK_CLAUDE"] = "1"
os.environ["STUDIO_MOCK_VOICE"] = "1"

from studio import config, db  # noqa: E402

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
TED = FIXTURES / "ted.png"
KEIKO = FIXTURES / "keiko.png"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    real_connect = socket.socket.connect

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "::1", "localhost") and not isinstance(address, (str, bytes)):
            raise AssertionError(f"A test tried to reach the network ({address}). Tests must not call real APIs.")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch, tmp_path):
    """Every test gets demo mode, fake keys and its own empty data folder."""
    monkeypatch.setattr(config, "MOCK_CLAUDE", True)
    monkeypatch.setattr(config, "MOCK_VOICE", True)
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "ELEVENLABS_API_KEY", "test-key-not-real")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    db.init()
    yield


@pytest.fixture
def fast_voice(monkeypatch):
    """Demo narration at a very fast pace, so rendered test videos are a few seconds long."""
    from studio.pipeline import voice
    monkeypatch.setattr(voice, "WORDS_PER_SEC", 40.0)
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
