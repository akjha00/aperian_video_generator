"""Step 1: read names, chart colours and 0-100 placements from a team profile screenshot."""
import base64
import hashlib
import mimetypes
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

# Placements measured by hand for the two sample screenshots, so demo mode gives real numbers for them.
SAMPLES = {
    "72d1e64c02cfb1a3e1938320b6b3be42f688638aaab405279e039ea88833bfc9": Extraction(
        people=[Person(name="Ted", color="#E4572E", values=[4, 22, 0, 30, 17]),
                Person(name="Addie", color="#5E9150", values=[20, 44, 46, 62, 68]),
                Person(name="Caroline", color="#E8C46A", values=[41, 33, 50, 30, 25]),
                Person(name="Mike", color="#7AAEEA", values=[76, 59, 54, 69, 48]),
                Person(name="Torben", color="#A99BE0", values=[32, 38, 32, 53, 29])],
        leader="Ted", left_out=[], problem="", notes="Demo mode: values measured by hand from Ted's sample screenshot."),
    "92065f8fa68ce4794256fdb8751bdd68e39d9ca45b027e1df5b99a2405171308": Extraction(
        people=[Person(name="Keiko", color="#EB603B", values=[2, 57, 21, 44, 34]),
                Person(name="Simone-Eva", color="#F4B78A", values=[3, 44, 44, 18, 55]),
                Person(name="Janet", color="#6D9A65", values=[7, 56, 69, 48, 63]),
                Person(name="Ekaterina", color="#508FC8", values=[17, 52, 69, 69, 51]),
                Person(name="Lisa", color="#8080C8", values=[55, 44, 36, 84, 59])],
        leader="Keiko", left_out=["Custom Learning Solutions"], problem="",
        notes="Demo mode: values measured by hand from Keiko's sample screenshot."),
}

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


def extract(image_path) -> dict:
    data = open(image_path, "rb").read()
    if config.MOCK_CLAUDE:
        sample = SAMPLES.get(hashlib.sha256(data).hexdigest())
        if not sample:
            raise UnreadableScreenshot("The app is in demo mode, which can only use the two sample screenshots "
                                       "(Ted's and Keiko's teams). Add an Anthropic API key to read any screenshot. "
                                       "See Settings for how.")
        return clean(sample)

    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    media = mimetypes.guess_type(str(image_path))[0] or "image/png"
    resp = client.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media,
                                         "data": base64.standard_b64encode(data).decode()}},
            {"type": "text", "text": PROMPT}]}],
        output_format=Extraction,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise UnreadableScreenshot("This screenshot couldn't be read. Try a clearer, uncropped screenshot.")
    check(resp.parsed_output)
    return clean(resp.parsed_output)
