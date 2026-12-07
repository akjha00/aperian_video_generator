"""Reading the screenshot: demo-mode samples, parsing Claude's answer, and every 'can't read this' case."""
import anthropic
import pytest

from studio import config
from studio.pipeline import extract
from studio.pipeline.extract import Extraction, Person, UnreadableScreenshot

from conftest import KEIKO, TED
from fakes import FakeAnthropic


def people(*rows):
    return [Person(name=n, color=c, values=v) for n, c, v in rows]


def use_claude(monkeypatch, parsed, stop_reason="end_turn"):
    monkeypatch.setattr(config, "MOCK_CLAUDE", False)
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(parsed, stop_reason))


# --- demo mode -------------------------------------------------------------------------------------------

def test_demo_reads_keiko_sample():
    team = extract.extract(KEIKO)
    assert [p["name"] for p in team["people"]] == ["Keiko", "Simone-Eva", "Janet", "Ekaterina", "Lisa"]
    assert team["leader"] == "Keiko"
    assert team["left_out"] == ["Custom Learning Solutions"]
    assert team["people"][0]["values"] == [2, 57, 21, 44, 34]


def test_demo_reads_ted_sample():
    team = extract.extract(TED)
    assert team["leader"] == "Ted"
    assert len(team["people"]) == 5
    assert all(len(p["values"]) == 5 for p in team["people"])


def test_demo_rejects_other_screenshots(tmp_path):
    other = tmp_path / "other.png"
    other.write_bytes(TED.read_bytes() + b"different")
    with pytest.raises(UnreadableScreenshot, match="demo mode"):
        extract.extract(other)


# --- with Claude (faked) ---------------------------------------------------------------------------------

def test_sends_the_image_and_cleans_the_answer(monkeypatch):
    parsed = Extraction(
        people=people(("Janet M", "#6d9a65", [7, 56, 69, 48, 63]),
                      ("Lisa", "not-a-colour", [-5, 120, 36.0, 84, 59]),
                      ("  Keiko ", "#EB603B", [2, 57, 21, 44, 34])),
        leader="Janet", left_out=["Team average"], problem="", notes="Two dots overlap on Risk.")
    use_claude(monkeypatch, parsed)
    team = extract.extract(TED)

    call = FakeAnthropic.calls[0]
    assert call["model"] == config.CLAUDE_MODEL
    blocks = call["messages"][0]["content"]
    assert blocks[0]["type"] == "image" and blocks[0]["source"]["media_type"] == "image/png"
    assert call["output_format"] is Extraction

    assert team["people"][0]["color"] == "#6D9A65"        # upper-cased
    assert team["people"][1]["color"] == "#888888"        # invalid colour replaced
    assert team["people"][1]["values"] == [0, 100, 36, 84, 59]  # clamped to 0-100, whole numbers
    assert team["people"][2]["name"] == "Keiko"           # trimmed
    assert team["leader"] == "Janet M"                    # "Janet" matched to "Janet M"
    assert team["left_out"] == ["Team average"]


def test_unknown_leader_becomes_blank(monkeypatch):
    parsed = Extraction(people=people(("Ann", "#111111", [1, 2, 3, 4, 5]), ("Bo", "#222222", [5, 4, 3, 2, 1])),
                        leader="Zed", left_out=[], problem="", notes="")
    use_claude(monkeypatch, parsed)
    assert extract.extract(TED)["leader"] == ""


@pytest.mark.parametrize("parsed, message", [
    (Extraction(people=[], leader="", left_out=[], problem="This doesn't look like a team profile chart.", notes=""),
     "doesn't look like a team profile"),
    (Extraction(people=people(("Ann", "#111111", [1, 2, 3, 4, 5])), leader="Ann", left_out=[], problem="", notes=""),
     "Fewer than two people"),
    (Extraction(people=people(("Ann", "#111111", [1, 2, 3]), ("Bo", "#222222", [1, 2, 3, 4, 5])),
                leader="Ann", left_out=[], problem="", notes=""),
     "Ann's placements couldn't all be read"),
])
def test_unreadable_screenshots_explain_why(monkeypatch, parsed, message):
    use_claude(monkeypatch, parsed)
    with pytest.raises(UnreadableScreenshot, match=message):
        extract.extract(TED)


def test_refusal_is_a_readable_error(monkeypatch):
    use_claude(monkeypatch, None, stop_reason="refusal")
    with pytest.raises(UnreadableScreenshot, match="couldn't be read"):
        extract.extract(TED)
