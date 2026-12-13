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
MAX_TASKS = 5    # the most advice topics one individual video covers (the example module has five)
AUTO_TASKS = 5   # how many the AI picks from the seven when none are chosen
LIST_TITLE = {"manage": "Common tasks for managers", "colleague": "Common tasks when working together"}
PRONOUNS = {"he": ("he", "him", "his"), "she": ("she", "her", "her"), "they": ("they", "them", "their")}


def make_values(you, country, country_values, person, pronoun, relation, notes=""):
    return {"people": [{"name": "You", "color": YOU_COLOR, "values": you},
                       {"name": country, "color": COUNTRY_COLOR, "values": country_values}],
            "country": country, "person": person.strip() or "your colleague",
            "pronoun": pronoun if pronoun in PRONOUNS else "they",
            "relation": "manage", "notes": notes}


def title_for(v):
    return f"Working with {v['person']}: You and the {v['country']} Profile"


class TaskSection(BaseModel):
    task: str
    dims: List[int]
    paragraphs: List[str]
    tips: List[str]


class CountryScript(BaseModel):
    tasks: List[str]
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


def chosen_tasks(tasks):
    return config.pick_topics(tasks, MAX_TASKS)


def prompt_for(v, tasks=None):
    sub, obj, pos = PRONOUNS[v["pronoun"]]
    person, country, rel = v["person"], v["country"], v["relation"]
    given = chosen_tasks(tasks)
    n = len(given) or AUTO_TASKS
    words = 295 + 55 * n
    if given:
        task_rule = f"tasks: exactly these, in this order, using these exact words: {', '.join(given)}."
        which = "in the order given in tasks"
    else:
        task_rule = (f"tasks: choose the {n} tasks, from this list (exact words, keep the list's order), where the "
                     f"gaps matter most for working with {person}: {', '.join(config.ADVICE_TOPICS)}.")
        which = "in the order of tasks"
    word = "task" if n == 1 else "tasks"
    who = f"you manage {person}" if rel == "manage" else f"you work alongside {person} as a colleague"
    return f"""Write the narration for a short narrated video module, about {words} words, for someone
whose GlobeSmart Profile is compared with the {country} country profile, because {who}, who is from {country}.
Address the viewer as "you" throughout. Refer to {person} as {sub}/{obj}/{pos}.

Placements, 0 = left end, 100 = right end:
{_profile_text(v)}

Shape:
- {task_rule}
- intro: three short paragraphs (about 75 words in all), shown over the two profiles. The first, word for word: "Let's take a few
  minutes to look at how your profile compares with the {country} profile, and what that might mean for
  {'how you manage' if rel == 'manage' else 'how you work with'} {person}." Then where the biggest gaps are.
  Say once, plainly, that a country profile is an average: {person} may sit closer to you or further away on
  any dimension, so it is worth checking with {obj}.
- tasks_intro: one paragraph (about 60 words) that introduces the {word} and then names each of them, {which},
  using their exact words. Each one appears on screen as you name it.
- sections: exactly one per task, same order, task names exactly as in tasks. For each:
  dims = the one to three dimension indices (0-4) that matter most for this task, given the gaps;
  paragraphs = exactly two paragraphs (40 to 70 words in all): the first on how you are likely to approach the
  task, given your end of those dimensions; the second on how {person}, if {sub} sits toward the {country} end,
  may see it, with one everyday example and one or two suggestions offered gently. The screen zooms into the
  descriptions of the dims you choose; your ends are circled during the first paragraph and the {country} ends
  when the second begins, so name those ends ("Task", "Relationship") in the matching paragraph.
  tips = three or four short lines for a summary card (each under 14 words, plain, practical, starting with a
  verb, like "Ask for input one-on-one, in an informal setting"). They can be direct; they are on screen, not
  spoken.
- bridge: one short paragraph (about 30 words) spoken over the summary of all the tips, "Bridging the gaps".
- closing: two paragraphs (about 130 words in all). The first, over the two profiles again, includes word for
  word: "None of these differences is a problem in itself. They only cause trouble if they are not understood
  and you are not willing to make adjustments." The second is shown over the full page of dimension descriptions:
  suggest the viewer talk with {person} about these observations, ask how {sub} prefers to work, and come back to
  these descriptions when planning a conversation.

{WORDING_RULES.replace("- Never mention a country, nationality or culture, and never explain a style by age, gender, seniority, role or" + chr(10) + "  personality type.", "- Mention " + country + " only as the country profile. Never generalise about people from " + country + ", and never explain a style by" + chr(10) + "  age, gender, seniority, role or personality type.")}

Background from the GlobeSmart Profile docs. Use it as source material, in your own words, following the
wording rules (never copy phrases about foreigners, business partners or other cultures):
{_background(v)}"""


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:24] or "task"


STEPS = (0.0, 0.4, 0.75)   # the zoom-in: rows lifting off the page (then the lifted view itself)


def plan(v, cs: CountryScript, tasks=None) -> dict:
    """Turn the AI's answer into the usual script.json: frames (with a kind) and units (with sections), timed like
    the example module: the task list builds up as each task is named; each task zooms into its rows, circles the
    viewer's ends just after, and the country's ends when the second paragraph starts; the closing moves from the
    profiles to the descriptions page."""
    tasks = (chosen_tasks(tasks) or chosen_tasks(cs.tasks)[:AUTO_TASKS]
             or [x.task for x in cs.sections][:AUTO_TASKS])
    by_task = {s.task.strip().lower(): s for s in cs.sections}
    secs = [by_task.get(t.lower()) or (cs.sections[i] if i < len(cs.sections) else None) for i, t in enumerate(tasks)]
    gaps = [d for g, d in _gaps(v) if g >= 15][:3] or [_gaps(v)[0][1]]
    title = LIST_TITLE[v["relation"]]
    frames = [{"id": "01_full", "kind": "chart", "focus": "all", "rows": []},
              {"id": "02_gaps", "kind": "chart", "focus": "all", "rows": sorted(gaps)}]
    frames += [{"id": f"03_tasks_{n}", "kind": "tasks", "focus": "all", "rows": [], "title": title, "items": tasks,
                "shown": n} for n in range(len(tasks) + 1)]
    units = []
    for i, text in enumerate(cs.intro):
        units.append({"text": text, "show": "01_full" if i == 0 else ("02_gaps" if i == 1 else ""),
                      "section": "Introduction" if i == 0 else ""})
    for i, text in enumerate(cs.tasks_intro):
        units.append({"text": text, "show": "03_tasks_0" if i == 0 else "", "section": title if i == 0 else ""})
    cards = []
    for k, (task, sec) in enumerate(zip(tasks, secs)):
        if sec is None:
            continue
        dims = sorted({d for d in sec.dims if 0 <= d <= 4})[:3] or gaps[:1]
        fid = f"{k + 4:02d}_{_slug(task)}"
        for n, st in enumerate(STEPS, 1):
            frames.append({"id": f"{fid}__s{n}", "kind": "zoom", "focus": "all", "rows": dims, "step": st,
                           "circles": "none"})
        frames.append({"id": fid, "kind": "zoom", "focus": "all", "rows": dims, "step": 1.0, "circles": "none"})
        frames.append({"id": f"{fid}_you", "kind": "zoom", "focus": "all", "rows": dims, "step": 1.0, "circles": "you"})
        frames.append({"id": f"{fid}_both", "kind": "zoom", "focus": "all", "rows": dims, "step": 1.0, "circles": "both"})
        for j, text in enumerate(sec.paragraphs):
            show = f"{fid}__s1" if j == 0 else (f"{fid}_both" if j == 1 else "")
            units.append({"text": text, "show": show, "section": task if j == 0 else ""})
        cards.append({"title": task, "tips": [t.strip() for t in sec.tips if t.strip()][:4]})
    frames.append({"id": "10_bridge", "kind": "bridge", "focus": "all", "rows": [], "cards": cards})
    for i, text in enumerate(cs.bridge):
        units.append({"text": text, "show": "10_bridge" if i == 0 else "", "section": "Bridging the gaps" if i == 0 else ""})
    frames.append({"id": "11_close", "kind": "chart", "focus": "all", "rows": []})
    frames.append({"id": "12_descriptions", "kind": "desc", "focus": "all", "rows": []})
    n = len(cs.closing)
    for i, text in enumerate(cs.closing):
        show = "11_close" if i == 0 else ("12_descriptions" if i == n - 1 else "")
        units.append({"text": text, "show": show, "section": "Closing" if i == 0 else ""})
    s = normalise({"title": title_for(v), "frames": frames, "units": units}, [p["name"] for p in v["people"]])
    # Continue buttons after each task and after the bridging summary, as in the example module
    for u in s["units"]:
        u["pause"] = False
    from .script import sections
    for name, idx in sections(s["units"]):
        if name in tasks or name == "Bridging the gaps":
            s["units"][idx[-1]]["pause"] = True
    return timed_changes(s)


def timed_changes(s):
    """(Re)attach the picture changes that happen inside a paragraph. Called again after the script is edited."""
    frames = {f["id"]: f for f in s["frames"]}
    for i, u in enumerate(s["units"]):
        u.pop("then", None)
        show = u.get("show") or ""
        f = frames.get(show, {})
        if f.get("kind") == "tasks" and f.get("shown") == 0:
            base = show[: -len("_0")]
            u["then"] = [{"show": f"{base}_{n}", "at": item} for n, item in enumerate(f.get("items", []), 1)
                         if f"{base}_{n}" in frames]
        elif show.endswith("_title") and show[: -len("_title")] + "_lead" in frames:   # team leader videos
            u["then"] = [{"show": show[: -len("_title")] + "_lead", "after": 1.8}]
        elif show.endswith("__s1"):
            fid = show[: -len("__s1")]
            then = [{"show": f"{fid}__s2", "after": 0.45}, {"show": f"{fid}__s3", "after": 0.6},
                    {"show": fid, "after": 0.75}, {"show": f"{fid}_you", "after": 1.9}]
            nxt = s["units"][i + 1] if i + 1 < len(s["units"]) else {}
            if nxt.get("show") != f"{fid}_both":   # one paragraph only: circle the country's ends part-way through
                then.append({"show": f"{fid}_both", "after": 7.0})
            u["then"] = [c for c in then if c["show"] in frames]
    return s


def write_script(v, tasks=None) -> dict:
    return plan(v, ask(prompt_for(v, tasks), CountryScript), tasks)
