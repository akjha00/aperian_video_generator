"""The GlobeSmart background docs, the default voice, and the built-in end screen."""
import importlib

from studio import config, knowledge
from studio.pipeline import extract, render, script

from conftest import KEIKO


def test_advice_library_covers_every_end_of_every_dimension():
    data = knowledge.advice()
    assert len(data["comparisons"]) == 30 and len(data["general"]) == 158
    for d in range(5):
        for side in (0, 1, "middle"):
            assert knowledge.advice_for(d, side), (d, side)
    assert all("<" not in g["advice"] for g in data["general"])       # html tags stripped


def test_dimension_descriptions_match_the_chart():
    assert [D["ends"] for D in knowledge.DIMENSIONS] == config.DIMS
    assert "Value thoroughness over speed" in knowledge.dimension_brief([2])
    assert knowledge.END_SCREEN.exists()


def test_claude_prompt_carries_the_docs(monkeypatch):
    team = extract.extract(KEIKO)
    text = script._background(team, "leader", "Keiko")
    assert "How do I derive my identity?" in text            # Understanding your GlobeSmart Profile
    assert "Style switching" in text                         # FAQ
    assert "Working with people toward" in text              # advice that fits this team


def test_team_template_uses_faq_advice_for_clusters():
    team = extract.extract(KEIKO)
    s = script.write_script(team, "team", None)
    joined = " ".join(u["text"] for u in s["units"])
    assert any(m in joined for pair in script.CLUSTER_MISS.values() for m in pair)


def test_default_voice_is_the_product_voice(monkeypatch):
    try:
        for value in ("", "JBFqnCBsd6RMkjVDRZzb"):       # unset, or left over from the old .env.example
            monkeypatch.setenv("ELEVENLABS_VOICE_ID", value)
            assert importlib.reload(config).ELEVENLABS_VOICE_ID == "umanVmw5KXdXCflmFv3k"
        monkeypatch.setenv("ELEVENLABS_VOICE_ID", "myOwnVoice")
        assert importlib.reload(config).ELEVENLABS_VOICE_ID == "myOwnVoice"
    finally:
        monkeypatch.delenv("ELEVENLABS_VOICE_ID")
        importlib.reload(config)


def test_built_in_end_screen_is_used_without_an_upload():
    from studio import db
    team = extract.extract(KEIKO)
    s = script.write_script(team, "leader", "Keiko")
    pdir = db.project_dir(3)
    render.frames(pdir, team, s)
    assert (pdir / "frames" / "descriptions.png").exists()
