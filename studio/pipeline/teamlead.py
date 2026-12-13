"""The team leader video, in the format of the client's "Joyce leading her team" module.

It opens on the whole team's chart, lists the leadership tasks chosen (or three the AI picks) (each appears as it is named), and goes
back to the chart. Then, for each task: the task's title over the chart; the leader alone, with the rows that
matter highlighted and the leader's markers ringed; the teammates who sit furthest away, a few at a time, ringed
on those rows; and the descriptions of those dimensions, lifted off the descriptions page. It ends on "Bridging the
gaps" (a card of short tips per task), the whole chart again, and the full descriptions page. The module pauses
with a Continue button after each task and after "Bridging the gaps".
"""
import re
from typing import List

from pydantic import BaseModel

from .. import config
from .country import timed_changes
from .script import WORDING_RULES, _background, _team_text, ask, normalise, sections

TASK_CHOICES = config.ADVICE_TOPICS   # the client's seven advice topics
MAX_TASKS = 4        # the most topics one leader video covers (the module has three; four stays under five minutes)
AUTO_TASKS = 3       # how many the AI picks when none are chosen
LIST_TITLE = "Common leadership tasks"
STEPS = (0.0, 0.4, 0.75)   # the description cards lifting off the page


class Group(BaseModel):
    people: List[str]
    dims: List[int]
    text: str


class LeadTask(BaseModel):
    task: str
    dims: List[int]
    leader: str
    groups: List[Group]
    advice: str
    tips: List[str]


class LeadScript(BaseModel):
    tasks: List[str]
    intro: str
    tasks_intro: str
    overview: str
    sections: List[LeadTask]
    bridge: str
    closing: List[str]


def parse_tasks(text, limit=MAX_TASKS):
    """Tasks as a list, tidied: from the pull-down (a list) or from older projects, where they were typed
    ("Persuading, Driving innovation; ...")."""
    items = text if isinstance(text, (list, tuple)) else re.split(r"[,;\n]+", text or "")
    out = []
    for t in items:
        t = " ".join(str(t).split()).strip(" .")
        if t and t.lower() not in [x.lower() for x in out]:
            out.append(t[:1].upper() + t[1:])
    return out[:limit]


def focus_names(team, leader, focus):
    """The teammates the video should focus on: names on the chart, not the leader."""
    names = [p["name"] for p in team["people"] if p["name"] != leader]
    return [n for n in names if n in (focus or [])]


def title_for(leader, tasks):
    names = [t.lower() for t in tasks]
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"{leader} leading the team: {joined}" if names else f"Suggestions for a Team Leader - {leader}"


NUMBERS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}


def prompt_for(team, leader, tasks=None, focus=None):
    given = parse_tasks(tasks or [])
    n = len(given) or AUTO_TASKS
    if given:
        task_rule = f"tasks: exactly these, in this order and with these exact words: {', '.join(given)}."
    else:
        task_rule = (f"tasks: choose the {NUMBERS[n]} leadership tasks where the gaps between {leader} and the "
                     f"{'teammates named below' if focus else 'team'} matter most, from this list (exact words): "
                     + ", ".join(TASK_CHOICES) + ".")
    names = [p["name"] for p in team["people"] if p["name"] != leader]
    focus = focus_names(team, leader, focus)
    words = 230 + 100 * n
    focus_rule = ""
    if focus:
        focus_rule = f"""
{leader} asked for this analysis to focus on {_names(focus)}. Base the tasks' dimensions, the overview and the
groups on how {leader} compares with {'this teammate' if len(focus) == 1 else 'these teammates'}: every group's
people come from {_names(focus)}. Mention other teammates only briefly, if at all.
"""
    task_word = "task" if n == 1 else "tasks"
    return f"""Write the narration for a short narrated video module, about {words} words, for
{leader}, the leader of this team, about leading the team through {NUMBERS[n]} common leadership {task_word}. Address
{leader} as "you" throughout.

Placements, 0 = left end, 100 = right end:
{_team_text(team)}

The team members other than {leader}: {', '.join(names)}.
{focus_rule}
Shape:
- {task_rule}
- intro: one paragraph (about 25 words), over the whole team's chart. Word for word to begin: "Let's take a few
  minutes to look at your team, {leader}, and at what your profile might mean for some common leadership tasks."
- tasks_intro: one paragraph (about 25 words) that names the {NUMBERS[n]} {task_word}, in order, using their exact
  words. Each one appears on screen as you name it.
- overview: one paragraph (about 45 words), back on the whole chart: where {leader} sits compared with the
  {'teammates in focus' if focus else 'team'}, and which of them sit furthest away on which dimensions.
- sections: exactly one per task, same order, task names exactly as in tasks. For each:
  dims = the one to three dimension indices (0-4) that matter most for this task, given where {leader} and the
  team sit;
  leader = one paragraph (about 25 words): how you are likely to approach the task, given your end of those
  dimensions. The screen shows only you, with those rows highlighted and your markers circled;
  groups = two or three paragraphs (about 20 words each), each about one to three teammates who sit together and
  away from you on one or two of those dims: people = their exact names, dims = those rows, text = how they may
  experience your approach, or how you may read them. Their markers are circled on those rows as you speak;
  advice = one paragraph (about 35 words) with one everyday example and one or two suggestions offered gently,
  shown over the descriptions of the dims you chose;
  tips = four short lines for a summary card (each under 14 words, plain, practical, starting with a verb, like
  "Share your proposal and the background ahead of time"). They can be direct; they are on screen, not spoken.
- bridge: one short paragraph (about 25 words) spoken over the summary of all the tips, "Bridging the gaps".
- closing: two paragraphs (about 110 words in all). The first, over the whole chart again, includes word for word:
  "None of these placements is a problem in itself. Differences like these only cause trouble if they are not
  understood and you are not willing to make adjustments." The second is shown over the full page of dimension
  descriptions and includes word for word: "As a leader, talk to your team about these observations, and ask them
  what other things they notice about the profile."

{WORDING_RULES}

{_background(team, "leader", leader, focus)}"""


def _names(lst):
    return lst[0] if len(lst) == 1 else ", ".join(lst[:-1]) + " and " + lst[-1]


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:24] or "task"


def plan(team, leader, ls: LeadScript, tasks=None, focus=None) -> dict:
    """The AI's answer -> script.json (frames with a kind, units with sections, Continue points, timed changes)."""
    names = [p["name"] for p in team["people"]]
    tasks = (parse_tasks(tasks or []) or parse_tasks([s.task for s in ls.sections], AUTO_TASKS)
             or parse_tasks(ls.tasks, AUTO_TASKS))
    focus = focus_names(team, leader, focus)
    by_task = {s.task.strip().lower(): s for s in ls.sections}
    secs = [by_task.get(t.lower()) or (ls.sections[i] if i < len(ls.sections) else None) for i, t in enumerate(tasks)]
    chart = lambda fid, **kw: {"id": fid, "kind": "chart", "focus": "all", "rows": [], "title": "", **kw}
    frames = [chart("01_full")]
    frames += [{"id": f"03_tasks_{n}", "kind": "tasks", "focus": "all", "rows": [], "title": LIST_TITLE,
                "items": tasks, "shown": n} for n in range(len(tasks) + 1)]
    frames.append(chart("03_overview"))
    units = [{"text": ls.intro, "show": "01_full", "section": "Introduction"},
             {"text": ls.tasks_intro, "show": "03_tasks_0", "section": ""},
             {"text": ls.overview, "show": "03_overview", "section": ""}]
    cards = []
    for k, (task, sec) in enumerate(zip(tasks, secs)):
        if sec is None:
            continue
        dims = list(dict.fromkeys(d for d in sec.dims if 0 <= d <= 4))[:3] or [0]
        fid = f"{k + 4:02d}_{_slug(task)}"
        frames.append(chart(f"{fid}_title", title=task))
        frames.append(chart(f"{fid}_lead", title=task, focus=[leader], rows=sorted(dims), circles=[leader]))
        units.append({"text": sec.leader, "show": f"{fid}_title", "section": task})
        groups = sec.groups[:3]
        if focus:   # keep to the teammates asked for, when the AI strayed
            kept = [g for g in groups if any(n in focus for n in g.people)]
            groups = [Group(people=[n for n in g.people if n in focus], dims=g.dims, text=g.text) for g in kept] or groups
        for j, g in enumerate(groups):
            people = [n for n in g.people if n in names and n != leader]
            if not people:
                units.append({"text": g.text, "show": "", "section": ""}); continue
            rows = sorted({d for d in g.dims if 0 <= d <= 4}) or sorted(dims)
            gid = f"{fid}_g{j + 1}"
            frames.append(chart(gid, title=task, focus=[leader] + people, rows=rows, circles=people))
            units.append({"text": g.text, "show": gid, "section": ""})
        for n, st in enumerate(STEPS, 1):
            frames.append({"id": f"{fid}_desc__s{n}", "kind": "zoom", "focus": "all", "rows": dims, "order": dims,
                           "step": st, "title": task})
        frames.append({"id": f"{fid}_desc", "kind": "zoom", "focus": "all", "rows": dims, "order": dims, "step": 1.0,
                       "title": task})
        units.append({"text": sec.advice, "show": f"{fid}_desc__s1", "section": ""})
        cards.append({"title": task, "tips": [t.strip() for t in sec.tips if t.strip()][:4]})
    frames.append({"id": "10_bridge", "kind": "bridge", "focus": "all", "rows": [], "cards": cards})
    units.append({"text": ls.bridge, "show": "10_bridge", "section": "Bridging the gaps"})
    frames.append(chart("11_close"))
    frames.append({"id": "12_descriptions", "kind": "desc", "focus": "all", "rows": []})
    n = len(ls.closing)
    for i, text in enumerate(ls.closing):
        show = "11_close" if i == 0 else ("12_descriptions" if i == n - 1 else "")
        units.append({"text": text, "show": show, "section": "Closing" if i == 0 else ""})
    s = normalise({"title": title_for(leader, tasks), "frames": frames, "units": units}, names)
    for u in s["units"]:
        u["pause"] = False
    for name, idx in sections(s["units"]):
        if name in tasks or name == "Bridging the gaps":
            s["units"][idx[-1]]["pause"] = True
    return timed_changes(s)


def write_script(team, leader, tasks=None, focus=None) -> dict:
    return plan(team, leader, ask(prompt_for(team, leader, tasks, focus), LeadScript), tasks, focus)
