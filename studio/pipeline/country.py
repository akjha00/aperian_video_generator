"""The one-person country comparison video ("Working with Antonio: You and the Brazil Profile").

The viewer's own profile is compared with a country profile, for working with one person from that country.
The video opens on the two profiles, lists common tasks, then zooms into the dimension descriptions for each
task, ends on a "Bridging the gaps" summary and closes on the profiles and the descriptions.

values.json for these projects:
  {"people": [{"name": "You", ...}, {"name": "<country>", ...}],   (so the values editor and chart work as usual)
   "country": "Brazil", "person": "Antonio", "pronoun": "he", "relation": "manage"}
"""
import re
from typing import List

from pydantic import BaseModel

from .. import config, knowledge
from .script import WORDING_RULES, ask, normalise

YOU_COLOR, COUNTRY_COLOR = "#F4532B", "#F5A05A"
TASKS = {
    "manage": ["Building Trust", "Obtaining Input", "Giving Feedback", "Delegating Tasks", "Making Decisions"],
    "colleague": ["Building Trust", "Obtaining Input", "Giving Feedback", "Running Meetings", "Making Decisions"],
}
LIST_TITLE = {"manage": "Common tasks for managers", "colleague": "Common tasks when working together"}
PRONOUNS = {"he": ("he", "him", "his"), "she": ("she", "her", "her"), "they": ("they", "them", "their")}


def make_values(you, country, country_values, person, pronoun, relation, notes=""):
    return {"people": [{"name": "You", "color": YOU_COLOR, "values": you},
                       {"name": country, "color": COUNTRY_COLOR, "values": country_values}],
            "country": country, "person": person.strip() or "your colleague",
            "pronoun": pronoun if pronoun in PRONOUNS else "they",
            "relation": relation if relation in TASKS else "manage", "notes": notes}


def title_for(v):
    return f"Working with {v['person']}: You and the {v['country']} Profile"


class TaskSection(BaseModel):
    task: str
    dims: List[int]
    paragraphs: List[str]
    tips: List[str]


class CountryScript(BaseModel):
    intro: List[str]
    tasks_intro: List[str]
    sections: List[TaskSection]
    bridge: List[str]
    closing: List[str]


def _gaps(v):
    you, them = v["people"][0]["values"], v["people"][1]["values"]
    return sorted(((abs(a - b), d) for d, (a, b) in enumerate(zip(you, them))), reverse=True)


def _profile_text(v):
    you, them = v["people"][0]["values"], v["people"][1]["values"]
    lines = []
    for d, ((a, b), y, c) in enumerate(zip(config.DIMS, you, them)):
        lines.append(f"{d} {a}-{b}: you {y}, {v['country']} {c} (gap {abs(y - c)})")
    return "\n".join(lines)


def _background(v):
    you, them = v["people"][0]["values"], v["people"][1]["values"]
    tips = []
    for gap, d in _gaps(v):
        if gap < 10:
            continue
        side = 1 if them[d] > you[d] else 0
        label = knowledge.DIMENSIONS[d]["ends"][side]
        for t in knowledge.advice_for(d, side, limit=4):
            tips.append(f"- Working with people toward {label}: {t}")
    return (f"The five dimensions, and what people toward each end tend to do:\n{knowledge.dimension_brief()}\n\n"
            "From the FAQ:\n" + "\n".join(f"- {f}" for f in knowledge.FAQ_POINTS) +
            "\n- Country profiles are averages of many people. Any one person may sit well to the left or right of "
            "their country's placement.\n\nAdvice from the Profile Advice library for the larger gaps:\n" +
            ("\n".join(tips) or "- (no large gaps)"))


def prompt_for(v):
    sub, obj, pos = PRONOUNS[v["pronoun"]]
    person, country, rel = v["person"], v["country"], v["relation"]
    tasks = TASKS[rel]
    who = f"you manage {person}" if rel == "manage" else f"you work alongside {person} as a colleague"
    return f"""Write the narration for a short narrated video module, about 600 words (four minutes), for someone
whose GlobeSmart Profile is compared with the {country} country profile, because {who}, who is from {country}.
Address the viewer as "you" throughout. Refer to {person} as {sub}/{obj}/{pos}.

Placements, 0 = left end, 100 = right end:
{_profile_text(v)}

Shape:
- intro: two or three paragraphs, shown over the two profiles. The first, word for word: "Let's take a few
  minutes to look at how your profile compares with the {country} profile, and what that might mean for
  {'how you manage' if rel == 'manage' else 'how you work with'} {person}." Then where the biggest gaps are.
  Say once, plainly, that a country profile is an average: {person} may sit closer to you or further away on
  any dimension, so it is worth checking with {obj}.
- tasks_intro: one paragraph introducing these tasks, in this order: {', '.join(tasks)}.
- sections: exactly one per task above, same order, task names exactly as written. For each:
  dims = the one to three dimension indices (0-4) that matter most for this task, given the gaps;
  paragraphs = two to four short paragraphs: how you are likely to approach the task, how it may come across to
  someone toward the {country} side and how {obj} approach may come across to you, one everyday example, and one
  or two suggestions offered gently. The screen shows the descriptions of the dims you choose, zoomed in, with
  your end and the {country} end circled, so refer to those words where it helps.
  tips = three or four short lines for a summary card (each under 14 words, plain, practical, starting with a
  verb, like "Ask for input one-on-one, in an informal setting"). They can be direct; they are on screen, not
  spoken.
- bridge: one or two paragraphs spoken over the summary of all the tips, called "Bridging the gaps".
- closing: two short paragraphs. Include, word for word: "None of these differences is a problem in itself.
  They only cause trouble if they are not understood and you are not willing to make adjustments." End by
  suggesting the viewer talk with {person} about these observations and ask how {sub} prefers to work.

{WORDING_RULES.replace("- Never mention a country, nationality or culture, and never explain a style by age, gender, seniority, role or" + chr(10) + "  personality type.", "- Mention " + country + " only as the country profile. Never generalise about people from " + country + ", and never explain a style by" + chr(10) + "  age, gender, seniority, role or personality type.")}

Background from the GlobeSmart Profile docs. Use it as source material, in your own words, following the
wording rules (never copy phrases about foreigners, business partners or other cultures):
{_background(v)}"""


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:24] or "task"


def plan(v, cs: CountryScript) -> dict:
    """Turn Claude's answer into the usual script.json: frames (with a kind) and units (with sections)."""
    tasks = TASKS[v["relation"]]
    by_task = {s.task.strip().lower(): s for s in cs.sections}
    secs = [by_task.get(t.lower()) or (cs.sections[i] if i < len(cs.sections) else None) for i, t in enumerate(tasks)]
    gaps = [d for g, d in _gaps(v) if g >= 15][:3] or [_gaps(v)[0][1]]
    frames = [{"id": "01_full", "kind": "chart", "focus": "all", "rows": []},
              {"id": "02_gaps", "kind": "chart", "focus": "all", "rows": sorted(gaps)},
              {"id": "03_tasks", "kind": "tasks", "focus": "all", "rows": [], "title": LIST_TITLE[v["relation"]],
               "items": tasks}]
    units = []
    for i, text in enumerate(cs.intro):
        units.append({"text": text, "show": "01_full" if i == 0 else ("02_gaps" if i == 1 else ""),
                      "section": "Introduction" if i == 0 else ""})
    for i, text in enumerate(cs.tasks_intro):
        units.append({"text": text, "show": "03_tasks" if i == 0 else "", "section": LIST_TITLE[v["relation"]] if i == 0 else ""})
    cards = []
    for k, (task, sec) in enumerate(zip(tasks, secs)):
        if sec is None:
            continue
        dims = sorted({d for d in sec.dims if 0 <= d <= 4})[:3] or gaps[:1]
        fid = f"{k + 4:02d}_{_slug(task)}"
        frames.append({"id": fid, "kind": "zoom", "focus": "all", "rows": dims})
        for j, text in enumerate(sec.paragraphs):
            units.append({"text": text, "show": fid if j == 0 else "", "section": task if j == 0 else ""})
        cards.append({"title": task, "tips": [t.strip() for t in sec.tips if t.strip()][:4]})
    frames.append({"id": "10_bridge", "kind": "bridge", "focus": "all", "rows": [], "cards": cards})
    for i, text in enumerate(cs.bridge):
        units.append({"text": text, "show": "10_bridge" if i == 0 else "", "section": "Bridging the gaps" if i == 0 else ""})
    frames.append({"id": "11_close", "kind": "chart", "focus": "all", "rows": []})
    for i, text in enumerate(cs.closing):
        units.append({"text": text, "show": "11_close" if i == 0 else "", "section": "Closing" if i == 0 else ""})
    s = normalise({"title": title_for(v), "frames": frames, "units": units}, [p["name"] for p in v["people"]])
    # Continue buttons after each task and after the bridging summary, as in the example module
    for u in s["units"]:
        u["pause"] = False
    from .script import sections
    for name, idx in sections(s["units"]):
        if name in tasks or name == "Bridging the gaps":
            s["units"][idx[-1]]["pause"] = True
    return s


def write_script(v) -> dict:
    return plan(v, ask(prompt_for(v), CountryScript))
