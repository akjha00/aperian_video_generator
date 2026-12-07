"""Writing the script: the built-in template, tidying Claude's answer, and the wording rules."""
import re

import anthropic
import pytest

from studio import config
from studio.pipeline import script
from studio.pipeline.script import Frame, Script, Unit

from conftest import KEIKO, TED
from fakes import FakeAnthropic
from studio.pipeline import extract

BANNED = [r"\bshould\b", r"\bneed to\b", r"\bmake sure\b", r"blind ?spot", r"strength", r"weakness"]


def check_script(s, names):
    ids = [f["id"] for f in s["frames"]]
    assert ids[0] == "01_full" and len(ids) == len(set(ids))
    assert s["units"][0]["show"] == "01_full"
    for u in s["units"]:
        assert u["text"].strip()
        assert u["show"] in ids or u["show"] == ""
        for pat in BANNED:
            assert not re.search(pat, u["text"], re.I), f"wording rule broken: {pat!r} in {u['text']!r}"
    for f in s["frames"]:
        assert f["focus"] == "all" or set(f["focus"]) <= set(names)
        assert all(0 <= r <= 4 for r in f["rows"])


@pytest.mark.parametrize("shot, leader", [(KEIKO, "Keiko"), (TED, "Ted")])
def test_leader_template(shot, leader):
    team = extract.extract(shot)
    names = [p["name"] for p in team["people"]]
    s = script.write_script(team, "leader", leader)
    check_script(s, names)
    assert s["title"] == f"Suggestions for a Team Leader - {leader}"
    assert s["units"][0]["text"].startswith(f"Let's take a few minutes to look at your team, {leader}.")
    assert "None of these placements is a problem in itself." in " ".join(u["text"] for u in s["units"])
    words = sum(len(u["text"].split()) for u in s["units"])
    assert 250 < words < 900


def test_team_template():
    team = extract.extract(TED)
    s = script.write_script(team, "team", None)
    check_script(s, [p["name"] for p in team["people"]])
    assert s["units"][-1]["text"].startswith("As you think about your own team")


def test_normalise_tidies_up():
    raw = {"title": "T",
           "frames": [{"id": "02 odd/id!", "focus": ["Ann", "Ghost"], "rows": [1, 9, 1]},
                      {"id": "02 odd/id!", "focus": ["Ann", "Bo"], "rows": []}],
           "units": [{"text": "  Hello.  ", "show": ""}, {"text": "   ", "show": "x"},
                     {"text": "Next.", "show": "missing"}]}
    s = script.normalise(raw, ["Ann", "Bo"])
    ids = [f["id"] for f in s["frames"]]
    assert ids == ["01_full", "02_odd_id_", "02_odd_id__b"]   # 01_full added, ids made safe and unique
    assert s["frames"][1]["focus"] == ["Ann"]                 # unknown name dropped
    assert s["frames"][1]["rows"] == [1]                      # bad and repeated rows dropped
    assert s["frames"][2]["focus"] == "all"                   # everyone listed = everyone
    assert [u["text"] for u in s["units"]] == ["Hello.", "Next."]   # empty paragraph removed
    assert s["units"][0]["show"] == "01_full" and s["units"][1]["show"] == ""


def test_claude_path_is_shaped_into_a_script(monkeypatch):
    team = extract.extract(KEIKO)
    parsed = Script(title="Suggestions for a Team Leader - Keiko",
                    frames=[Frame(id="01_full", focus_everyone=True, focus=[], rows=[]),
                            Frame(id="02_keiko", focus_everyone=False, focus=["Keiko"], rows=[2, 4])],
                    units=[Unit(text="Let's take a few minutes.", show="01_full"),
                           Unit(text="You sit toward Risk.", show="02_keiko"),
                           Unit(text="More on that.", show="")])
    monkeypatch.setattr(config, "MOCK_CLAUDE", False)
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(parsed))
    s = script.write_script(team, "leader", "Keiko")
    prompt = FakeAnthropic.calls[0]["messages"][0]["content"]
    assert "Keiko: Independent-Interdependent 2" in prompt and "blind spot" in prompt
    assert s["frames"][0]["focus"] == "all" and s["frames"][1]["focus"] == ["Keiko"]
    assert [u["show"] for u in s["units"]] == ["01_full", "02_keiko", ""]


def test_claude_refusal(monkeypatch):
    team = extract.extract(TED)
    monkeypatch.setattr(config, "MOCK_CLAUDE", False)
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(None, "refusal"))
    with pytest.raises(RuntimeError):
        script.write_script(team, "team", None)
