"""Reading the screenshot: parsing Claude's answer, the country comparison, and every 'can't read this' case."""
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
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(parsed, stop_reason))


# --- the sample screenshots, read by the test stand-in for Claude ---------------------------------------

def test_reads_keiko_sample():
    team = extract.extract(KEIKO)
    assert [p["name"] for p in team["people"]] == ["Keiko", "Simone-Eva", "Janet", "Ekaterina", "Lisa"]
    assert team["leader"] == "Keiko"
    assert team["left_out"] == ["Custom Learning Solutions"]


def test_missing_key_is_a_clear_message(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    with pytest.raises(config.MissingKey, match="ANTHROPIC_API_KEY is missing from the .env file"):
        extract.extract(TED)


def test_jpeg_screenshots_are_sent_as_jpeg(monkeypatch, tmp_path):
    from PIL import Image
    jpg = tmp_path / "shot.png"            # saved under a .png name, as uploads are
    Image.open(TED).convert("RGB").save(jpg, "JPEG")
    use_claude(monkeypatch, Extraction(people=people(("A", "#111111", [1, 2, 3, 4, 5]), ("B", "#222222", [5, 4, 3, 2, 1])),
                                       leader="A", left_out=[], problem="", notes=""))
    extract.extract(jpg)
    assert FakeAnthropic.calls[0]["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"


# --- one person and a country ---------------------------------------------------------------------------

def test_country_screenshot(monkeypatch):
    use_claude(monkeypatch, extract.CountryExtraction(you=[4, 22, -3, 30, 17], country=" Brazil ",
                                                      country_values=[70, 55, 45, 60, 177], problem="", notes="ok"))
    ex = extract.extract_country(TED)
    assert ex == {"country": "Brazil", "you": [4, 22, 0, 30, 17], "country_values": [70, 55, 45, 60, 100], "notes": "ok"}
    assert FakeAnthropic.calls[0]["output_format"] is extract.CountryExtraction


@pytest.mark.parametrize("parsed, message", [
    (extract.CountryExtraction(you=[], country="", country_values=[], problem="No country is shown.", notes=""),
     "No country is shown"),
    (extract.CountryExtraction(you=[1, 2, 3], country="Brazil", country_values=[1, 2, 3, 4, 5], problem="", notes=""),
     "couldn't all be read"),
])
def test_country_screenshot_problems(monkeypatch, parsed, message):
    use_claude(monkeypatch, parsed)
    with pytest.raises(UnreadableScreenshot, match=message):
        extract.extract_country(TED)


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


# --- Gemini, when chosen in Settings ------------------------------------------------------------------

def test_gemini_reads_the_sample(monkeypatch):
    from fake_claude import FakeGemini
    config.set_ai_provider("gemini")
    team = extract.extract(TED)
    assert [p["name"] for p in team["people"]][0] == "Ted" and team["leader"] == "Ted"
    assert FakeGemini.calls[0]["model"] == config.GEMINI_MODEL
    assert FakeGemini.calls[0]["config"].response_json_schema["title"] == "Extraction"


def test_gemini_missing_key_is_a_clear_message(monkeypatch):
    config.set_ai_provider("gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with pytest.raises(config.MissingKey, match="GEMINI_API_KEY is missing from the .env file"):
        extract.extract(TED)


@pytest.mark.parametrize("text", [None, "", "{not json", '{"people": "nope"}'])
def test_gemini_bad_or_blocked_answer_is_a_readable_error(monkeypatch, text):
    from types import SimpleNamespace
    from google import genai
    config.set_ai_provider("gemini")
    monkeypatch.setattr(genai, "Client", lambda **kw: SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **k: SimpleNamespace(text=text))))
    with pytest.raises(UnreadableScreenshot, match="couldn't be read"):
        extract.extract(TED)


def test_gemini_model_default_and_override():
    assert config.gemini_model("") == config.gemini_model(None) == "gemini-4-carbon"
    assert config.gemini_model("gemini-4-argon") == "gemini-4-carbon"    # closed to new users
    assert config.gemini_model(" gemini-9-future ") == "gemini-9-future"


def test_gemini_unknown_model_says_how_to_fix_it(monkeypatch):
    from types import SimpleNamespace
    from google import genai
    from google.genai import errors
    config.set_ai_provider("gemini")

    def not_found(**k):
        raise errors.ClientError(404, {"error": {"code": 404, "message": "This model is no longer available to new "
                                                 "users.", "status": "NOT_FOUND"}})
    monkeypatch.setattr(genai, "Client", lambda **kw: SimpleNamespace(models=SimpleNamespace(generate_content=not_found)))
    with pytest.raises(config.SetupProblem, match="Open the .env file in the team-video-studio folder, change GEMINI_MODEL"):
        extract.extract(TED)
