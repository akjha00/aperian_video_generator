"""Step 1: read names, chart colours and 0-100 placements from a team profile screenshot."""
import base64
from typing import List

from pydantic import BaseModel

from .. import config


class Person(BaseModel):
    name: str
    color: str
    values: List[int]


class Extraction(BaseModel):
    people: List[Person]
    leader: str
    left_out: List[str]
    problem: str
    notes: str


class UnreadableScreenshot(Exception):
    """The screenshot can't be turned into a video; the message is shown to the person."""


PROMPT = """This is a screenshot of a GlobeSmart team profile chart.

Layout: people are shown as chips along the top, each outlined in that person's chart colour. Below are five
horizontal tracks, top to bottom:
  0 Independent (left) - Interdependent (right)
  1 Egalitarianism (left) - Status (right)
  2 Risk (left) - Certainty (right)
  3 Direct (left) - Indirect (right)
  4 Task (left) - Relationship (right)
Each person has one dot on every track, joined by a line in their colour.

For every person, estimate their placement on each track as a whole number from 0 (dot at the left end of the
grey track) to 100 (dot at the right end). Measure against the ends of the grey track, not the labels.
- Dots can overlap. Follow the connecting lines from track to track to tell people apart.
- A chip that is a group or organisation marker (a group icon, "team average", a company or programme name)
  is not a person: leave it out of people and list its label in left_out.
- Use first names only (drop surname initials such as "Janet M" -> "Janet").
- color: a hex colour close to that person's line, like "#E4572E".
- values: exactly five integers, in track order 0..4.
- leader: the person whose chip and line are drawn bold or highlighted (usually the viewer's own profile),
  exactly as written in people. Use "" if no one is highlighted.
- problem: "" if the chart is readable. Otherwise one plain sentence saying what is wrong, for example "This
  doesn't look like a GlobeSmart team profile chart", "Part of the chart is cut off, so some placements can't be
  read", or "Two people's lines overlap too much to tell apart".
- notes: one or two sentences on anything uncertain (overlapping dots, cropped chart).
"""

def clean(ex: Extraction) -> dict:
    people = []
    for p in ex.people:
        vals = (list(p.values) + [50] * 5)[:5]
        color = p.color if p.color.startswith("#") and len(p.color) == 7 else "#888888"
        people.append({"name": p.name.strip(), "color": color.upper(),
                       "values": [max(0, min(100, int(v))) for v in vals]})
    names = [p["name"] for p in people]
    leader = ex.leader.strip()
    if leader not in names:  # tolerate "Janet M" vs "Janet"
        leader = next((n for n in names if leader and (n.startswith(leader) or leader.startswith(n))), "")
    return {"people": people, "leader": leader, "left_out": ex.left_out, "notes": ex.notes}


def check(ex: Extraction):
    if ex.problem.strip():
        raise UnreadableScreenshot(ex.problem.strip())
    if len(ex.people) < 2:
        raise UnreadableScreenshot("Fewer than two people could be found on this chart. Upload a screenshot that "
                                   "shows the whole team profile, with the names along the top.")
    for p in ex.people:
        if len(p.values) != 5:
            raise UnreadableScreenshot(f"{p.name}'s placements couldn't all be read. Upload a screenshot that shows "
                                       "all five rows of the chart.")


def _media_type(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/png"


def _read(image_path, prompt, model_cls):
    """Ask Claude to read a screenshot into model_cls."""
    config.require_keys(voice=False)
    data = open(image_path, "rb").read()
    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    resp = client.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": _media_type(data),
                                         "data": base64.standard_b64encode(data).decode()}},
            {"type": "text", "text": prompt}]}],
        output_format=model_cls,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise UnreadableScreenshot("This screenshot couldn't be read. Try a clearer, uncropped screenshot.")
    return resp.parsed_output


def extract(image_path) -> dict:
    ex = _read(image_path, PROMPT, Extraction)
    check(ex)
    return clean(ex)


# ------------------------------------------------------------------ one person compared with a country

class CountryExtraction(BaseModel):
    you: List[int]
    country: str
    country_values: List[int]
    problem: str
    notes: str


COUNTRY_PROMPT = """This is a screenshot of a GlobeSmart Profile that compares one person ("You", or the person's
name) with a country profile.

Layout: five horizontal tracks, top to bottom:
  0 Independent (left) - Interdependent (right)
  1 Egalitarianism (left) - Status (right)
  2 Risk (left) - Certainty (right)
  3 Direct (left) - Indirect (right)
  4 Task (left) - Relationship (right)
The person has one marker on every track, and so does the country; each set is joined by a line and named in a
chip or legend.

For both, estimate each placement as a whole number from 0 (marker at the left end of the grey track) to 100
(marker at the right end). Measure against the ends of the track, not the labels.
- you: the person's five values, in track order.
- country: the country's name as shown (for example "Brazil").
- country_values: the country's five values, in track order.
- problem: "" if the chart is readable. Otherwise one plain sentence saying what is wrong, for example "This
  doesn't look like a GlobeSmart profile chart", "No country is shown next to the person's profile", or "Part of
  the chart is cut off, so some placements can't be read". If several countries or people are shown, say which
  one is missing or ambiguous in a sentence.
- notes: one or two sentences on anything uncertain.
"""


def _five(vals):
    return [max(0, min(100, int(v))) for v in (list(vals) + [50] * 5)[:5]]


def extract_country(image_path) -> dict:
    ex = _read(image_path, COUNTRY_PROMPT, CountryExtraction)
    if ex.problem.strip():
        raise UnreadableScreenshot(ex.problem.strip())
    if len(ex.you) != 5 or len(ex.country_values) != 5 or not ex.country.strip():
        raise UnreadableScreenshot("The placements couldn't all be read. Upload a screenshot that shows all five "
                                   "rows of the chart, with both your profile and the country profile.")
    return {"country": ex.country.strip(), "you": _five(ex.you), "country_values": _five(ex.country_values),
            "notes": ex.notes}
