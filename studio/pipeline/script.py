"""Step 2: write the narration script, split into units, each tied to a chart frame.

script.json: {"title": str,
              "units": [{"text": str, "show": frame id or "",            # "" keeps the current frame
                         "section": str,                                # name of the section this starts, or ""
                         "pause": bool}],                               # module player: Continue button after it
              "frames": [{"id": str, "focus": "all" | [names], "rows": [0-4]}]}
"""
from typing import List

from pydantic import BaseModel

from .. import config, knowledge

WORDING_RULES = """Wording rules (apply to every sentence):
- No "strengths and weaknesses" language; never frame a placement as an asset or a deficit.
- Never imply that similar profiles are better, or that differences are a problem in themselves.
- Never use "blind spot". Say what the group may miss, or may be oblivious to.
- There is no right end and no good or bad place on a dimension. Describe tendencies with "is likely to",
  "may" and "tends to", never as fixed traits.
- Every person's style makes sense from where they sit. Pair each tendency with how it may be read by someone
  at the other end.
- Never mention a country, nationality or culture, and never explain a style by age, gender, seniority, role or
  personality type.
- Advice is offered, not instructed. Vary the opener: "One suggestion for you is to...", "It will help if you
  can...", "You might consider...", "Something you could try is...", "One approach is to...", "Your team may
  benefit if you...", "A small step that can help is...". Never "you should", "you need to" or "make sure".
- Make advice concrete: an agreement with the team, ground rules about when to act alone and when to check in,
  which processes stay fixed and which can flex, a one-on-one follow-up.
- Plain spoken sentences, mostly under 20 words. No numbers, tables or parenthetical asides.
- One short, everyday example per section."""

LEADER_SHAPE = """Leader-focused video ("Suggestions for a Team Leader - {leader}"), about 600 words, addressed to
{leader} as "you" throughout.
- Unit 1, word for word: "Let's take a few minutes to look at your team, {leader}. We'll look at where your style
  sits compared with your team, and what that might mean for how you lead the team." (show 01_full)
- Unit 2 starts "If you look at this chart, one thing stands out straight away." and says where {leader} sits
  relative to everyone else (show a frame focused on {leader} with the rows where they sit apart).
- Then one section per dimension (or merged theme) with a real gap: the leader's likely style, how the people
  furthest away may read it and how the leader may read them, one everyday example, one or two pieces of advice.
  Each section opens on its own frame highlighting that row (and the people named, if useful).
- Closing: a short summary that folds in where working together may feel easy and whose view is easiest to miss.
  Then, word for word: "None of these placements is a problem in itself. Differences like these only cause trouble
  if they are not understood and you are not willing to make adjustments." Then, word for word: "As a leader, talk
  to your team about these observations, and ask them what other things they notice about the profile. And
  discuss the adjustments that you - and they - might be willing to make to improve the functioning of your
  team." (show a closing frame with everyone, no highlight)"""

TEAM_SHAPE = """Team overview video, about 600 words, for the whole team.
- Unit 1: "In the next few minutes, we'll look at one team's profile. We'll look at where they cluster, where they
  differ, and what those differences might mean for how they work together." (show 01_full)
- Unit 2 starts "If you look at this team chart, two things stand out straight away." then the clusters and the
  spread.
- Then one section per notable point (a cluster and what the group may all miss, a wide gap between people, a
  person who stands apart), each with an everyday example, on its own frame.
- Closing: a short summary, then word for word: "None of these placements is a problem in itself. Differences
  like these only cause trouble if they are not understood and you are not willing to make adjustments." Then:
  "As you think about your own team, consider three questions. Where do we cluster, and what might we be missing
  because of it? Where are we furthest apart, and where could that lead to a misread? And whose voice is easiest
  to overlook?" (closing frame with everyone)"""


class Frame(BaseModel):
    id: str
    focus_everyone: bool
    focus: List[str]
    rows: List[int]


class Unit(BaseModel):
    text: str
    show: str
    section: str


class Script(BaseModel):
    title: str
    frames: List[Frame]
    units: List[Unit]


def _team_text(team):
    lines = []
    for p in team["people"]:
        parts = [f"{a}-{b} {v}" for (a, b), v in zip(config.DIMS, p["values"])]
        lines.append(f"{p['name']}: " + ", ".join(parts))
    return "\n".join(lines)


def _side(v):
    return 0 if v < 40 else 1 if v > 60 else "middle"


def _background(team, kind, leader, focus=None):
    """Source material from the GlobeSmart docs: dimension descriptions, FAQ points, and the advice that fits
    where the people this video is about actually sit (only the people in focus, when some were chosen)."""
    people = team["people"]
    if kind == "leader" and leader in [p["name"] for p in people]:
        me = next(p for p in people if p["name"] == leader)
        others = [p for p in people if p["name"] != leader] or people
    else:
        me, others = None, people
    others = [p for p in others if p["name"] in (focus or [])] or others
    tips = []
    for d in range(5):
        if me is not None:   # advice for working with the people furthest from the leader
            avg = sum(p["values"][d] for p in others) / len(others)
            sides = [1 if avg > me["values"][d] else 0] if abs(avg - me["values"][d]) >= 10 else []
        else:                # advice for each end the team occupies
            sides = sorted({_side(p["values"][d]) for p in others}, key=str)
        for side in sides:
            label = "the middle" if side == "middle" else knowledge.DIMENSIONS[d]["ends"][side]
            for t in knowledge.advice_for(d, side, limit=3):
                tips.append(f"- Working with people toward {label} ({knowledge.DIMENSIONS[d]['name']}): {t}")
    return f"""Background from the GlobeSmart Profile docs. Use it as source material for what each placement tends
to mean and for the advice. Put it in your own words so that it follows the wording rules: never copy a phrase
that mentions a country, culture, foreigners or business partners, and turn instructions into offered suggestions.

The five dimensions, and what people toward each end tend to do:
{knowledge.dimension_brief()}

From the FAQ for teams:
""" + "\n".join(f"- {f}" for f in knowledge.FAQ_POINTS) + """

Advice from the Profile Advice library that fits this team:
""" + ("\n".join(tips) or "- (no large gaps; use the descriptions above)")


def normalise(s: dict, names) -> dict:
    """Make ids unique and valid, drop unknown names, and make sure every 'show' points at a real frame."""
    frames, seen = [], set()
    for f in s["frames"]:
        fid = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in f["id"])[:40] or "frame"
        while fid in seen:
            fid += "_b"
        seen.add(fid)
        focus = f["focus"]
        if focus != "all":
            focus = [n for n in focus if n in names] or "all"
            if focus != "all" and len(focus) == len(names):
                focus = "all"
        frames.append({**{k: v for k, v in f.items() if k not in ("id", "focus", "rows")},
                       "id": fid, "focus": focus, "rows": sorted({r for r in f["rows"] if 0 <= r <= 4})})
    if not frames or frames[0]["id"] != "01_full":
        frames.insert(0, {"id": "01_full", "focus": "all", "rows": []})
    ids = {f["id"] for f in frames}
    kept = [u for u in s["units"] if u["text"].strip()]
    units = [{"text": u["text"].strip(), "show": u.get("show") if u.get("show") in ids else "",
              "section": (u.get("section") or "").strip()[:60], "pause": bool(u.get("pause"))} for u in kept]
    for u, src in zip(units, kept):   # timed picture changes inside a paragraph (country videos)
        then = [c for c in src.get("then") or [] if c.get("show") in ids]
        if then:
            u["then"] = then
    if units:
        units[0]["show"] = units[0]["show"] or "01_full"
        units[0]["section"] = units[0]["section"] or "Introduction"
        if not any("pause" in u for u in kept):   # fresh script: place the Continue buttons
            default_pauses(units)
        units[-1]["pause"] = False                 # nothing to continue to after the last paragraph
    return {"title": s.get("title", ""), "frames": frames, "units": units}


def sections(units):
    """[(section name, [unit indices])] in order."""
    out = []
    for i, u in enumerate(units):
        if u.get("section") or not out:
            out.append((u.get("section") or "Introduction", []))
        out[-1][1].append(i)
    return out


def default_pauses(units):
    """A Continue button at the end of every main section: not after the opening two sections (the introduction
    and the first look at the chart or the list), and not after the closing."""
    secs = sections(units)
    for _, idx in secs[2:-1]:
        units[idx[-1]]["pause"] = True


def write_script(team: dict, kind: str, leader: str | None, tasks=None, focus=None) -> dict:
    if kind == "leader" and leader:   # the leader video follows the "Joyce leading her team" module
        from . import teamlead
        return teamlead.write_script({**team, "leader": leader}, leader, tasks, focus)
    names = [p["name"] for p in team["people"]]
    shape = LEADER_SHAPE.format(leader=leader) if kind == "leader" else TEAM_SHAPE
    focus = [n for n in names if n in (focus or [])]
    if focus and len(focus) < len(names):
        who = focus[0] if len(focus) == 1 else ", ".join(focus[:-1]) + " and " + focus[-1]
        shape += f"""
- Focus: this analysis was asked to focus on {who}. Build the sections around where {'this person sits' if
  len(focus) == 1 else 'these people sit'} compared with each other and with the rest of the team, and highlight
  {'them' if len(focus) > 1 else 'this person'} in the frames. Mention others only as far as it helps."""
    prompt = f"""Write the narration script for a short narrated video about this team's GlobeSmart Profile.

Placements, 0 = left end, 100 = right end:
{_team_text(team)}

{shape}

{WORDING_RULES}

{_background(team, kind, leader, focus)}

Output:
- title: "Suggestions for a Team Leader - {leader}" for a leader video, otherwise "Team Profile - A Brief Overview".
- frames: the visuals. id like "02_{(leader or 'team').lower()}" or "04_risk"; focus_everyone true, or false
  with focus listing the people to highlight (exact names from the list); rows = dimension indices to highlight
  (0 Independent, 1 Egalitarianism, 2 Risk, 3 Direct, 4 Task). The first frame is "01_full" (everyone, no rows).
- units: one per spoken paragraph, in order. "show" = the frame id that appears when this paragraph starts, or ""
  to keep the current frame. Split a paragraph where the visual should change.
- section: a short name (2-4 words, like "Risk and Certainty" or "Bringing it together") on the first paragraph
  of each part of the video: the opening, the first look at the chart, each section, and the closing. "" on
  every other paragraph. The video is watched as a module that pauses with a Continue button at the end of each
  main section, so each section should stand on its own."""
    s = ask(prompt, Script)
    raw = {"title": s.title,
           "frames": [{"id": f.id, "focus": "all" if f.focus_everyone else f.focus, "rows": f.rows} for f in s.frames],
           "units": [{"text": u.text, "show": u.show, "section": u.section} for u in s.units]}
    return normalise(raw, names)


def ask(prompt, model_cls):
    """One structured request to the AI chosen in Settings."""
    from . import ai
    out = ai.parse(prompt, model_cls)
    if out is None:
        raise RuntimeError(f"{config.ai_name()} could not write this script. Try again, or edit the values.")
    return out
