"""A stand-in for Claude in tests: answers each structured request the way the real model would be asked to,
without the network. Screenshots are 'read' from values measured by hand for the two sample screenshots, and
scripts come from a simple rule-based writer. Used through conftest (anthropic.Anthropic is replaced)."""
import hashlib
import re
from types import SimpleNamespace

from studio import config
from studio.pipeline.country import CountryScript, TaskSection
from studio.pipeline.extract import CountryExtraction, Extraction, Person
from studio.pipeline.script import Frame, Script, Unit
from studio.pipeline.teamlead import TASK_CHOICES, Group, LeadScript, LeadTask

SAMPLES = {
    "72d1e64c02cfb1a3e1938320b6b3be42f688638aaab405279e039ea88833bfc9": Extraction(
        people=[Person(name="Ted", color="#E4572E", values=[4, 22, 0, 30, 17]),
                Person(name="Addie", color="#5E9150", values=[20, 44, 46, 62, 68]),
                Person(name="Caroline", color="#E8C46A", values=[41, 33, 50, 30, 25]),
                Person(name="Mike", color="#7AAEEA", values=[76, 59, 54, 69, 48]),
                Person(name="Torben", color="#A99BE0", values=[32, 38, 32, 53, 29])],
        leader="Ted", left_out=[], problem="", notes="Values measured by hand from Ted's sample screenshot."),
    "92065f8fa68ce4794256fdb8751bdd68e39d9ca45b027e1df5b99a2405171308": Extraction(
        people=[Person(name="Keiko", color="#EB603B", values=[2, 57, 21, 44, 34]),
                Person(name="Simone-Eva", color="#F4B78A", values=[3, 44, 44, 18, 55]),
                Person(name="Janet", color="#6D9A65", values=[7, 56, 69, 48, 63]),
                Person(name="Ekaterina", color="#508FC8", values=[17, 52, 69, 69, 51]),
                Person(name="Lisa", color="#8080C8", values=[55, 44, 36, 84, 59])],
        leader="Keiko", left_out=["Custom Learning Solutions"], problem="",
        notes="Values measured by hand from Keiko's sample screenshot."),
}
UNKNOWN = Extraction(people=[], leader="", left_out=[], problem="This doesn't look like a GlobeSmart team profile chart.",
                     notes="")
COUNTRY = CountryExtraction(you=[4, 22, 0, 30, 17], country="Brazil", country_values=[70, 55, 45, 60, 77],
                            problem="", notes="")


class FakeClaude:
    calls = []

    def __init__(self, **kw):
        self.messages = SimpleNamespace(parse=self._parse)

    def _parse(self, **kw):
        FakeClaude.calls.append(kw)
        fmt = kw["output_format"]
        content = kw["messages"][0]["content"]
        if fmt is Extraction:
            data = __import__("base64").b64decode(content[0]["source"]["data"])
            out = SAMPLES.get(hashlib.sha256(data).hexdigest(), UNKNOWN)
        elif fmt is CountryExtraction:
            out = COUNTRY
        elif fmt is Script:
            out = _script_answer(content)
        elif fmt is CountryScript:
            out = _country_script(content)
        elif fmt is LeadScript:
            out = _lead_script(content)
        else:
            raise AssertionError(f"unexpected request for {fmt}")
        return SimpleNamespace(stop_reason="end_turn", parsed_output=out)


def _script_answer(prompt):
    people = []
    for m in re.finditer(r"^(.+?): Independent-Interdependent (\d+), Egalitarianism-Status (\d+), Risk-Certainty (\d+), "
                         r"Direct-Indirect (\d+), Task-Relationship (\d+)$", prompt, re.M):
        people.append({"name": m.group(1), "values": [int(m.group(k)) for k in range(2, 7)]})
    lm = re.search(r'"Suggestions for a Team Leader - ([^"]+)" for a leader video', prompt)
    leader = lm.group(1) if lm and "Leader-focused video" in prompt else None
    raw = rule_based({"people": people}, "leader" if leader else "team", leader)
    sections, cur = {}, None
    units = []
    for u in raw["units"]:
        sec = ""
        if u["show"] and u["show"] != cur:
            cur = u["show"]; sec = cur.split("_", 1)[-1].title()
        units.append(Unit(text=u["text"], show=u["show"], section=sec))
    frames = [Frame(id=f["id"], focus_everyone=f["focus"] == "all", focus=[] if f["focus"] == "all" else f["focus"],
                    rows=f["rows"]) for f in raw["frames"]]
    return Script(title=raw["title"], frames=frames, units=units)


def _country_script(prompt):
    m = re.search(r"tasks: exactly these, in this order, using these exact words: (.+?)\.\n", prompt)
    tasks = m.group(1).split(", ") if m else config.ADVICE_TOPICS[:5]
    person = re.search(r"because you (?:manage|work alongside) (\w+)", prompt).group(1)
    return CountryScript(
        tasks=tasks,
        intro=[f"Let's take a few minutes to look at how your profile compares with this profile, and what that "
               f"might mean for how you work with {person}.",
               "The biggest gaps are on Independent and Interdependent, and on Task and Relationship.",
               f"A country profile is an average, so {person} may sit closer to you on some dimensions."],
        tasks_intro=["Let's look at five common tasks: " + ", ".join(tasks) + "."],
        sections=[TaskSection(task=t, dims=[0, 4] if k % 2 == 0 else [1, 2, 3],
                              paragraphs=[f"When it comes to {t.lower()}, you are likely to move quickly.",
                                          f"To {person}, that may come across as rushed. One suggestion is to slow down."],
                              tips=["Ask for input one-on-one", "Take time to explain your reasoning",
                                    "Share information that is nice to know"])
                  for k, t in enumerate(tasks)],
        bridge=["Here are all the suggestions in one place."],
        closing=["None of these differences is a problem in itself. They only cause trouble if they are not "
                 "understood and you are not willing to make adjustments.",
                 f"Talk with {person} about these observations."])


def _lead_script(prompt):
    """A team leader script: the tasks given (or the first three choices), the leader, and two groups per task
    made of the teammates furthest from the leader on the task's rows."""
    m = re.search(r"exactly these, in this order and with these exact words: (.+?)\.\n", prompt)
    tasks = m.group(1).split(", ") if m else TASK_CHOICES[:3]
    leader = re.search(r"\n(\S+), the leader of this team", prompt).group(1)
    others = re.search(r"The team members other than \S+: (.+?)\.\n", prompt).group(1).split(", ")
    fm = re.search(r"asked for this analysis to focus on (.+?)\. Base", prompt, re.S)
    if fm:   # the teammates asked for come first, so the groups are made of them
        focus = re.split(r", | and ", " ".join(fm.group(1).split()))
        others = focus + [o for o in others if o not in focus]
    rows = [[0, 3, 1], [2], [3, 4]]
    secs = []
    for k, t in enumerate(tasks):
        dims = rows[k % 3]
        secs.append(LeadTask(
            task=t, dims=dims, leader=f"When it comes to {t.lower()}, you are likely to move quickly.",
            groups=[Group(people=others[:2], dims=dims[:1], text=f"{' and '.join(others[:2])} may want more time."),
                    Group(people=others[2:3], dims=dims[-1:], text=f"{others[2] if len(others) > 2 else others[0]} may read it differently.")],
            advice="Picture a new proposal. One suggestion for you is to share the background ahead of time.",
            tips=["Share your proposal ahead of time", "Invite open challenge", "Collect ideas in writing",
                  "Leave time to consult others"]))
    return LeadScript(
        tasks=tasks,
        intro=f"Let's take a few minutes to look at your team, {leader}, and at what your profile might mean for some "
              "common leadership tasks.",
        tasks_intro="We'll look at these: " + ", ".join(tasks) + ".",
        overview="You sit toward Independent and Risk, while much of the team sits further right.",
        sections=secs, bridge="Here are the suggestions in one place.",
        closing=["None of these placements is a problem in itself. Differences like these only cause trouble if they "
                 "are not understood and you are not willing to make adjustments.",
                 "As a leader, talk to your team about these observations, and ask them what other things they notice "
                 "about the profile."])


# Demo-mode wording, paraphrased from the GlobeSmart docs (studio/knowledge) to fit the wording rules.
TEND = {  # (left end tendency, right end tendency), written for "you are likely to ..." / "they tend to ..."
    0: ("act alone and voice disagreement openly",
        "put group harmony first and work things through together before moving ahead"),
    1: ("treat everyone much the same and feel free to challenge the views of people in charge",
        "defer to people in charge and adapt to differences in role and status"),
    2: ("decide quickly, value speed over thoroughness, and work out the rules along the way",
        "research the background, set up proper procedures first, and value thoroughness over speed"),
    3: ("come to the point quickly and give feedback plainly",
        "explain the background before coming to the point, and show disagreement in subtle ways"),
    4: ("move quickly to the task and build trust by reaching goals on schedule",
        "build trust through close personal relationships before getting down to the task"),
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
ADVICE = {  # (advice for a leader at the left end, advice for a leader at the right end), from Profile Advice
    0: ("One suggestion for you is to give people time to talk a decision through with each other before the "
        "meeting where it is made. For them, the meeting may be where a decision is confirmed, not where it is reached.",
        "You might consider agreeing with your team which decisions people can make on their own. And in meetings, "
        "make room for everyone who wants to give input, including people who disagree."),
    1: ("It will help if you can pause often to ask for questions, wait a little longer for answers, and follow up "
        "one on one with people who stay quiet.",
        "Something you could try is to invite questions and challenge as you go, and keep things informal, so "
        "people feel free to speak up."),
    2: ("A small step that can help is to share the relevant information before a meeting, and talk new ideas "
        "through one on one before asking for a decision.",
        "One approach is to make room for brainstorming, where ideas can be tested before they are fully formed, "
        "and to agree which steps can start before every detail is settled."),
    3: ("Your team may benefit if you follow up one on one after meetings, to check that a yes really means "
        "agreement and not only that the message was heard.",
        "It will help if you can give feedback that is specific and timely, with a concrete example, rather than "
        "a hint."),
    4: ("Something you could try is to set aside time for a personal check-in at the start of meetings, and to "
        "share news that is nice to know, not only what is needed for the task.",
        "You might consider ending each meeting with clear action steps, and keeping the opening chat short when "
        "time is tight."),
}
CLUSTER_MISS = {  # (team clusters toward left end, toward right end), from the FAQ for teams
    0: ("The group may miss the value of bringing other people in sooner, and of checking that everyone is on board.",
        "The group may take so long to reach agreement on every detail that action is delayed."),
    1: ("The group may miss how its informality looks to people who expect clear roles and formal channels.",
        "The group may miss ideas from people who wait to be asked before they speak up."),
    2: ("The group may move faster than is prudent, and involve the people it needs later than would be wise.",
        "The group may spend so long getting every detail settled in advance that action is seriously delayed."),
    3: ("The group may miss how its plain speaking lands with people who expect more context first.",
        "The group may miss disagreement that is never said out loud, and assume agreement where there is none."),
    4: ("The group may move faster than is prudent, and forget the people it would be wise to consult or "
        "involve sooner rather than later.",
        "The group may spend so long building relationships that deadlines start to slip."),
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
    ends = [DIMS[r][0] if me["values"][r] < avg else DIMS[r][1] for _, r, avg in top]
    units.append({"text": "If you look at this chart, one thing stands out straight away. "
                          f"You sit further toward {_names(ends)} than most of your team. "
                          "So what feels normal to you may be a stretch for others.", "show": frames[1]["id"]})
    missed = None
    for k, (_, r, avg) in enumerate(top):
        left = me["values"][r] < avg
        a, b = DIMS[r]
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
    side = DIMS[cluster_r][0] if avg < 50 else DIMS[cluster_r][1]
    units = [{"text": "In the next few minutes, we'll look at one team's profile. We'll look at where they cluster, "
                      "where they differ, and what those differences might mean for how they work together.",
              "show": "01_full"},
             {"text": "If you look at this team chart, two things stand out straight away. "
                      f"The team sits close together on {_names(list(DIMS[cluster_r]))}, toward {side}. "
                      "And on other dimensions, people are spread much further apart.", "show": "02_cluster"},
             {"text": f"When a whole team leans toward {side}, people are likely to "
                      f"{TEND[cluster_r][0 if avg < 50 else 1]}. "
                      "That is not a problem in itself, but it helps to be aware of what the team may be missing. "
                      f"{CLUSTER_MISS[cluster_r][0 if avg < 50 else 1]}", "show": ""}]
    for k, r in enumerate(wide):
        lo = min(people, key=lambda p: p["values"][r]); hi = max(people, key=lambda p: p["values"][r])
        fid = f"{k + 3:02d}_{ROW_ID[r]}"
        frames.append({"id": fid, "focus": [lo["name"], hi["name"]], "rows": [r]})
        a, b = DIMS[r]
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

DIMS = config.DIMS


class FakeGemini:
    """Stands in for google.genai.Client: answers through FakeClaude, as JSON text like Gemini's."""
    calls = []

    def __init__(self, api_key=None, **kw):
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        import base64
        FakeGemini.calls.append({"model": model, "contents": contents, "config": config})
        fmt = {m.__name__: m for m in (Extraction, CountryExtraction, Script, CountryScript, LeadScript)}[
            config.response_json_schema["title"]]
        content = []
        for c in contents:
            if isinstance(c, str):
                content.append({"type": "text", "text": c})
            else:
                content.append({"type": "image", "source": {"data": base64.b64encode(c.inline_data.data).decode()}})
        prompt = content[-1]["text"] if len(content) == 1 else content
        if len(content) == 1:
            content = prompt
        out = FakeClaude()._parse(output_format=fmt, messages=[{"role": "user", "content": content}])
        return SimpleNamespace(text=out.parsed_output.model_dump_json())
