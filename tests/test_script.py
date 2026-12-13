"""Writing the script: tidying Claude's answer, sections and Continue points, the country comparison script,
and the wording rules (checked on the test stand-in's scripts)."""
import re

import anthropic
from fake_claude import FakeClaude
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
def test_leader_script(shot, leader):
    """The team leader video follows the "Joyce leading her team" module."""
    team = extract.extract(shot)
    names = [p["name"] for p in team["people"]]
    s = script.write_script(team, "leader", leader)
    check_script(s, names)
    tasks = ["Building Trust", "Obtaining Input", "Giving Feedback"]   # none picked: the AI chooses three
    assert s["title"] == f"{leader} leading the team: building trust, obtaining input and giving feedback"
    assert s["units"][0]["text"].startswith(f"Let's take a few minutes to look at your team, {leader},")
    assert "None of these placements is a problem in itself." in " ".join(u["text"] for u in s["units"])
    assert [n for n, _ in script.sections(s["units"])] == ["Introduction", *tasks, "Bridging the gaps", "Closing"]
    secs = script.sections(s["units"])
    assert [s["units"][idx[-1]]["pause"] for _, idx in secs] == [False, True, True, True, True, False]
    frames = {f["id"]: f for f in s["frames"]}
    # intro: chart, the task list building up as each task is named, back to the chart
    assert [u["show"] for u in s["units"][:3]] == ["01_full", "03_tasks_0", "03_overview"]
    assert [c["at"] for c in s["units"][1]["then"]] == tasks
    # each task: title over the chart, then the leader alone with the rows ringed, then teammates, then the cards
    u = s["units"][3]
    assert u["show"] == "04_building_trust_title" and u["then"] == [{"show": "04_building_trust_lead", "after": 1.8}]
    lead = frames["04_building_trust_lead"]
    assert lead["focus"] == [leader] and lead["circles"] == [leader] and lead["rows"] == [0, 1, 3]
    g = frames["04_building_trust_g1"]
    assert g["focus"][0] == leader and leader not in g["circles"] and g["title"] == "Building Trust"
    desc = frames["04_building_trust_desc"]
    assert desc["kind"] == "zoom" and desc["order"] == [0, 3, 1] and desc["title"] == "Building Trust"
    bridge = frames["10_bridge"]
    assert [c["title"] for c in bridge["cards"]] == tasks and all(len(c["tips"]) == 4 for c in bridge["cards"])
    assert s["units"][-1]["show"] == "12_descriptions"
    words = sum(len(u["text"].split()) for u in s["units"])
    assert 100 < words < 900


def test_leader_tasks_can_be_chosen():
    from studio.pipeline import teamlead
    team = extract.extract(TED)
    # older projects kept typed tasks; they still work
    assert teamlead.parse_tasks("persuading;  driving innovation, , Making decisions, extra, more") == \
        ["Persuading", "Driving innovation", "Making decisions", "Extra"]
    s = script.write_script(team, "leader", "Ted", ["Giving Feedback", "Managing Meetings"])
    assert [n for n, _ in script.sections(s["units"])][1:3] == ["Giving Feedback", "Managing Meetings"]
    prompt = FakeClaude.calls[-1]["messages"][0]["content"]
    assert "exactly these, in this order and with these exact words: Giving Feedback, Managing Meetings" in prompt
    assert "two common leadership tasks" in prompt
    assert "blind spot" in prompt and "Ted: Independent-Interdependent 4" in prompt


def test_team_script():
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
    assert s["units"][0]["section"] == "Introduction"


def test_continue_buttons_go_after_each_main_section():
    names = ["Ann"]
    units = [{"text": t, "show": "", "section": sec} for t, sec in [
        ("a", "Introduction"), ("b", "What stands out"), ("c", ""), ("d", "Risk"), ("e", ""), ("f", "Direct"),
        ("g", "Closing"), ("h", "")]]
    s = script.normalise({"title": "T", "frames": [], "units": units}, names)
    assert [u["text"] for u in s["units"] if u["pause"]] == ["e", "f"]   # not after the opening two, nor the end
    # an edited script keeps the person's choices
    for u in s["units"]:
        u["pause"] = u["text"] == "b"
    assert [u["text"] for u in script.normalise(s, names)["units"] if u["pause"]] == ["b"]


def test_claude_path_is_shaped_into_a_script(monkeypatch):
    team = extract.extract(KEIKO)
    parsed = Script(title="Suggestions for a Team Leader - Keiko",
                    frames=[Frame(id="01_full", focus_everyone=True, focus=[], rows=[]),
                            Frame(id="02_keiko", focus_everyone=False, focus=["Keiko"], rows=[2, 4])],
                    units=[Unit(text="Let's take a few minutes.", show="01_full", section="Introduction"),
                           Unit(text="You sit toward Risk.", show="02_keiko", section="What stands out"),
                           Unit(text="More on that.", show="", section="")])
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(parsed))
    s = script.write_script(team, "team", None)
    prompt = FakeAnthropic.calls[0]["messages"][0]["content"]
    assert "Keiko: Independent-Interdependent 2" in prompt and "blind spot" in prompt
    assert s["frames"][0]["focus"] == "all" and s["frames"][1]["focus"] == ["Keiko"]
    assert [u["show"] for u in s["units"]] == ["01_full", "02_keiko", ""]


def test_claude_refusal(monkeypatch):
    team = extract.extract(TED)
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(None, "refusal"))
    with pytest.raises(RuntimeError):
        script.write_script(team, "team", None)


# --- country comparison ---------------------------------------------------------------------------------

def brazil(relation="manage"):
    from studio.pipeline import country
    return country.make_values([4, 22, 0, 30, 17], "Brazil", [70, 55, 45, 60, 77], "Antonio", "he", relation)


def test_country_script_shape():
    from studio.pipeline import country
    s = country.write_script(brazil())
    check_script(s, ["You", "Brazil"])
    assert s["title"] == "Working with Antonio: You and the Brazil Profile"
    kinds = [f.get("kind") for f in s["frames"]]
    assert kinds[:3] == ["chart", "chart", "tasks"] and kinds.count("tasks") == 6 and kinds.count("zoom") == 30
    assert "bridge" in kinds and kinds[-1] == "desc"
    # the list builds up as each task is named; each task zooms in, then circles your ends, then the country's
    tasks_unit = next(u for u in s["units"] if u["show"] == "03_tasks_0")
    assert [c["show"] for c in tasks_unit["then"]] == [f"03_tasks_{n}" for n in range(1, 6)]
    trust = [u for u in s["units"] if u["show"].startswith("04_building_trust")]
    assert [c["show"] for c in trust[0]["then"]] == ["04_building_trust__s2", "04_building_trust__s3",
                                                     "04_building_trust", "04_building_trust_you"]
    assert trust[1]["show"] == "04_building_trust_both"
    assert s["units"][-1]["show"] == "12_descriptions"
    names = [n for n, _ in script.sections(s["units"])]
    assert names == ["Introduction", "Common tasks for managers", "Building Trust", "Obtaining Input",
                     "Giving Feedback", "Persuading", "Managing Meetings", "Bridging the gaps", "Closing"]
    paused = [n for n, idx in script.sections(s["units"]) if s["units"][idx[-1]]["pause"]]
    assert paused == names[2:8]           # after each task and after the summary, as in the example module
    bridge = next(f for f in s["frames"] if f.get("kind") == "bridge")
    assert [c["title"] for c in bridge["cards"]] == names[2:7] and all(c["tips"] for c in bridge["cards"])


def test_country_prompt_uses_the_docs_and_allows_the_country(monkeypatch):
    from studio.pipeline import country
    prompt = country.prompt_for(brazil("colleague"))   # every individual video uses the manager format for now
    assert "choose the 5 tasks, from this list" in prompt and "Delegating Tasks" in prompt and "you manage Antonio" in prompt
    assert "Mention Brazil only as the country profile" in prompt
    assert "Never mention a country" not in prompt
    assert "country profile is an average" in prompt and "How do I derive my identity?" in prompt
    assert "Refer to Antonio as he/him/his" in prompt


def test_module_chapters_follow_the_spoken_timeline():
    from studio.pipeline import module
    units = [{"text": "a", "section": "Introduction", "pause": False}, {"text": "b", "section": "Risk", "pause": True},
             {"text": "c", "section": "Closing", "pause": False}]
    timeline = [{"start": 0, "end": 4.0}, {"start": 5.0, "end": 9.5}, {"start": 11.0, "end": 14.0}]
    data = module.chapters({"units": units}, timeline)
    assert data == {"sections": [[0, "Introduction"], [4.6, "Risk"], [10.6, "Closing"]], "pauses": [10.25]}


def test_timed_changes_land_when_the_words_are_spoken():
    from studio.pipeline import voice
    u = {"text": "First Building Trust, then Obtaining Input.", "then": [{"show": "a", "at": "building trust"},
                                                                          {"show": "b", "at": "Obtaining Input"},
                                                                          {"show": "c", "after": 3.0}]}
    chars = list(u["text"])
    align = {"characters": chars, "character_start_times_seconds": [i * 0.1 for i in range(len(chars))]}
    cues = voice._then_cues(u, 10.0, 5.0, align, 9.5, main_at=9.5)
    assert cues == [{"image": "a", "start": 10.6}, {"image": "b", "start": 12.7}, {"image": "c", "start": 12.82}]


def test_focus_people_shape_the_prompts():
    from studio.pipeline import teamlead
    team = extract.extract(KEIKO)
    prompt = teamlead.prompt_for({**team, "leader": "Keiko"}, "Keiko", [], ["Lisa", "Janet", "Keiko", "Ghost"])
    assert "asked for this analysis to focus on Janet and Lisa." in prompt
    assert "choose the three leadership tasks where the gaps between Keiko and the teammates named below" in prompt
    s = script.write_script(team, "team", None, focus=["Lisa"])
    prompt = FakeClaude.calls[-1]["messages"][0]["content"]
    assert "this analysis was asked to focus on Lisa" in prompt
    check_script(s, [p["name"] for p in team["people"]])
    script.write_script(team, "team", None)
    assert "asked to focus" not in FakeClaude.calls[-1]["messages"][0]["content"]
