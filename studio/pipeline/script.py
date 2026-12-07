"""Step 2: write the narration script, split into units, each tied to a chart frame.

script.json: {"title": str,
              "units": [{"text": str, "show": frame id or ""}],          # "" keeps the current frame
              "frames": [{"id": str, "focus": "all" | [names], "rows": [0-4]}]}
"""
from typing import List

from pydantic import BaseModel

from .. import config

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
        frames.append({"id": fid, "focus": focus, "rows": sorted({r for r in f["rows"] if 0 <= r <= 4})})
    if not frames or frames[0]["id"] != "01_full":
        frames.insert(0, {"id": "01_full", "focus": "all", "rows": []})
    ids = {f["id"] for f in frames}
    units = [{"text": u["text"].strip(), "show": u.get("show") if u.get("show") in ids else ""}
             for u in s["units"] if u["text"].strip()]
    if units:
        units[0]["show"] = units[0]["show"] or "01_full"
    return {"title": s.get("title", ""), "frames": frames, "units": units}


def write_script(team: dict, kind: str, leader: str | None) -> dict:
    names = [p["name"] for p in team["people"]]
    if config.MOCK_CLAUDE:
        s = rule_based(team, kind, leader)
        return normalise(s, names)

    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    shape = LEADER_SHAPE.format(leader=leader) if kind == "leader" else TEAM_SHAPE
    prompt = f"""Write the narration script for a short narrated video about this team's GlobeSmart Profile.

Placements, 0 = left end, 100 = right end:
{_team_text(team)}

{shape}

{WORDING_RULES}

Output:
- title: "Suggestions for a Team Leader - {leader}" for a leader video, otherwise "Team Profile - A Brief Overview".
- frames: the visuals. id like "02_{(leader or 'team').lower()}" or "04_risk"; focus_everyone true, or false
  with focus listing the people to highlight (exact names from the list); rows = dimension indices to highlight
  (0 Independent, 1 Egalitarianism, 2 Risk, 3 Direct, 4 Task). The first frame is "01_full" (everyone, no rows).
- units: one per spoken paragraph, in order. "show" = the frame id that appears when this paragraph starts, or ""
  to keep the current frame. Split a paragraph where the visual should change."""
    resp = client.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": prompt}],
        output_format=Script,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError("Claude could not write this script. Try again, or edit the values.")
    s = resp.parsed_output
    raw = {"title": s.title,
           "frames": [{"id": f.id, "focus": "all" if f.focus_everyone else f.focus, "rows": f.rows} for f in s.frames],
           "units": [{"text": u.text, "show": u.show} for u in s.units]}
    return normalise(raw, names)


# ---------------------------------------------------------------------------------------------------------
# Demo-mode writer: a plain, rule-based script from the placements, so the whole flow works without a key.

TEND = {  # (left end tendency, right end tendency), written for "you are likely to ..." / "they tend to ..."
    0: ("make decisions alone and take personal ownership of the work",
        "look for group input and shared ownership before moving ahead"),
    1: ("expect anyone to speak up and challenge ideas, whatever their position",
        "look to the person in charge for direction and respect clear roles"),
    2: ("move ahead before every detail is settled",
        "want a clear plan and more information before moving ahead"),
    3: ("say things plainly and expect the same in return",
        "read the context and choose words carefully to keep things smooth"),
    4: ("build trust by getting things done together",
        "build trust first through conversation and getting to know people"),
}
READ_AS = {  # how each end may come across from the other end (adjective phrases)
    0: ("too independent", "slow to commit"), 1: ("too blunt with people in charge", "reluctant to speak up"),
    2: ("rushed", "hesitant"), 3: ("harsh", "vague"), 4: ("a little cold", "slow to get started"),
}
EXAMPLE = {
    0: "Picture a decision about how to split up a new piece of work.",
    1: "Picture a meeting where a new idea is up for discussion.",
    2: "Picture a new project landing on a Monday morning.",
    3: "Picture giving feedback on a draft that needs real changes.",
    4: "Picture the first few minutes of a weekly team meeting.",
}
ADVICE = {  # (advice for a leader at the left end, advice for a leader at the right end)
    0: ("One suggestion for you is to agree with your team which decisions you will make alone and which you will talk through first.",
        "You might consider agreeing with your team which decisions people can make on their own, without waiting for the group."),
    1: ("It will help if you can say clearly when you are asking for input and when a decision is already made.",
        "Something you could try is to invite challenge openly, and thank people when they disagree with you."),
    2: ("A small step that can help is to share the reasoning behind a quick decision, and agree a short checkpoint for review.",
        "One approach is to agree which parts of a plan need to be settled, and which can be worked out along the way."),
    3: ("Before you give feedback, it may be worth asking how each person prefers to hear it, and following up one on one.",
        "Your team may benefit if you say the main point first, and then add the context around it."),
    4: ("Something you could try is to set aside a few minutes at the start of meetings for a personal check-in.",
        "You might consider agreeing a clear agenda and outcome for each meeting, alongside time to connect."),
}
ROW_ID = ["indep", "status", "risk", "direct", "task"]


def _names(lst):
    return lst[0] if len(lst) == 1 else ", ".join(lst[:-1]) + " and " + lst[-1]


def rule_based(team, kind, leader):
    people = team["people"]
    names = [p["name"] for p in people]
    if kind == "leader" and leader in names:
        return _leader_script(people, leader)
    return _team_script(people)


def _leader_script(people, leader):
    me = next(p for p in people if p["name"] == leader)
    others = [p for p in people if p["name"] != leader]
    gaps = []
    for r in range(5):
        avg = sum(p["values"][r] for p in others) / max(len(others), 1)
        gaps.append((abs(me["values"][r] - avg), r, avg))
    top = [g for g in sorted(gaps, reverse=True) if g[0] >= 10][:3] or sorted(gaps, reverse=True)[:2]
    frames = [{"id": "01_full", "focus": "all", "rows": []},
              {"id": f"02_{leader.lower()}", "focus": [leader], "rows": sorted(r for _, r, _ in top)}]
    units = [{"text": f"Let's take a few minutes to look at your team, {leader}. We'll look at where your style sits "
                      "compared with your team, and what that might mean for how you lead the team.", "show": "01_full"}]
    ends = [config.DIMS[r][0] if me["values"][r] < avg else config.DIMS[r][1] for _, r, avg in top]
    units.append({"text": "If you look at this chart, one thing stands out straight away. "
                          f"You sit further toward {_names(ends)} than most of your team. "
                          "So what feels normal to you may be a stretch for others.", "show": frames[1]["id"]})
    missed = None
    for k, (_, r, avg) in enumerate(top):
        left = me["values"][r] < avg
        a, b = config.DIMS[r]
        far = sorted(others, key=lambda p: p["values"][r], reverse=left)[:2]
        far_names = _names([p["name"] for p in far])
        missed = missed or far[0]["name"]
        fid = f"{k + 3:02d}_{ROW_ID[r]}"
        frames.append({"id": fid, "focus": "all", "rows": [r]})
        opener = "Let's start with" if k == 0 else "Now look at"
        mine, theirs = (TEND[r][0], TEND[r][1]) if left else (TEND[r][1], TEND[r][0])
        my_read, their_read = (READ_AS[r][0], READ_AS[r][1]) if left else (READ_AS[r][1], READ_AS[r][0])
        units.append({"text": f"{opener} {a} and {b}. "
                              f"You are likely to {mine}. {far_names} {'sits' if len(far) == 1 else 'sit'} furthest the other way. "
                              f"{'They' if len(far) > 1 else far[0]['name']} may tend to {theirs}.", "show": fid})
        units.append({"text": f"{EXAMPLE[r]} Your approach may feel natural to you. To {far_names}, it may come across "
                              f"as {my_read}. And their approach may come across to you as {their_read}.", "show": ""})
        units.append({"text": ADVICE[r][0 if left else 1], "show": ""})
    close_id = f"{len(frames) + 1:02d}_close"
    frames.append({"id": close_id, "focus": "all", "rows": []})
    near = min(others, key=lambda p: sum(abs(x - y) for x, y in zip(p["values"], me["values"])))
    units.append({"text": f"To sum up, working with {near['name']} may feel easy, because your styles sit close together. "
                          f"The view that may be easiest for you to miss is {missed}'s.", "show": close_id})
    units.append({"text": "None of these placements is a problem in itself. Differences like these only cause trouble "
                          "if they are not understood and you are not willing to make adjustments.", "show": ""})
    units.append({"text": "As a leader, talk to your team about these observations, and ask them what other things "
                          "they notice about the profile. And discuss the adjustments that you - and they - might be "
                          "willing to make to improve the functioning of your team.", "show": ""})
    return {"title": f"Suggestions for a Team Leader - {leader}", "frames": frames, "units": units}


def _team_script(people):
    spread = sorted(((max(p["values"][r] for p in people) - min(p["values"][r] for p in people), r)
                     for r in range(5)))
    cluster_r, wide = spread[0][1], [r for _, r in spread[::-1][:2]]
    frames = [{"id": "01_full", "focus": "all", "rows": []},
              {"id": "02_cluster", "focus": "all", "rows": [cluster_r]}]
    avg = sum(p["values"][cluster_r] for p in people) / len(people)
    side = config.DIMS[cluster_r][0] if avg < 50 else config.DIMS[cluster_r][1]
    units = [{"text": "In the next few minutes, we'll look at one team's profile. We'll look at where they cluster, "
                      "where they differ, and what those differences might mean for how they work together.",
              "show": "01_full"},
             {"text": "If you look at this team chart, two things stand out straight away. "
                      f"The team sits close together on {_names(list(config.DIMS[cluster_r]))}, toward {side}. "
                      "And on other dimensions, people are spread much further apart.", "show": "02_cluster"},
             {"text": f"When a whole team leans toward {side}, it tends to "
                      f"{TEND[cluster_r][0 if avg < 50 else 1]}. "
                      "What the group may all miss is how this looks to people outside the team, who may sit "
                      "the other way.", "show": ""}]
    for k, r in enumerate(wide):
        lo = min(people, key=lambda p: p["values"][r]); hi = max(people, key=lambda p: p["values"][r])
        fid = f"{k + 3:02d}_{ROW_ID[r]}"
        frames.append({"id": fid, "focus": [lo["name"], hi["name"]], "rows": [r]})
        a, b = config.DIMS[r]
        units.append({"text": f"Now look at {a} and {b}. {lo['name']} is likely to "
                              f"{TEND[r][0]}. {hi['name']} tends to "
                              f"{TEND[r][1]}.", "show": fid})
        units.append({"text": f"{EXAMPLE[r]} To {hi['name']}, {lo['name']}'s approach may come across as {READ_AS[r][0]}. "
                              f"To {lo['name']}, {hi['name']}'s approach may come across as {READ_AS[r][1]}. "
                              "Both make sense from where each person sits.", "show": ""})
    frames.append({"id": f"{len(frames) + 1:02d}_close", "focus": "all", "rows": []})
    units.append({"text": "None of these placements is a problem in itself. Differences like these only cause trouble "
                          "if they are not understood and you are not willing to make adjustments.",
                  "show": frames[-1]["id"]})
    units.append({"text": "As you think about your own team, consider three questions. Where do we cluster, and what "
                          "might we be missing because of it? Where are we furthest apart, and where could that lead "
                          "to a misread? And whose voice is easiest to overlook?", "show": ""})
    return {"title": "Team Profile - A Brief Overview", "frames": frames, "units": units}
