"""Background material from the GlobeSmart docs, used when writing scripts.

Sources (supplied by the client, 2026-12):
- "Descriptions of the GlobeSmart Dimensions.png": the five dimensions and what each end tends to mean.
  Also used as the default end screen (dimension_descriptions.png).
- "Understanding your GlobeSmart Profile.docx": the question each dimension answers, and a workplace example.
- "GlobeSmart_Profile_FAQ.pdf": how to talk about similar teams and style switching.
- "GlobeSmart Profile Advice.xlsx" and "Profile Advice Comparisons.xlsx": advice for working with people at
  each end (and the middle) of a dimension, in profile_advice.json (rebuild with tools/import_docs.py).
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
END_SCREEN = HERE / "dimension_descriptions.png"

# One entry per dimension, in chart order. "left"/"right" are the docs' bullets for each end.
DIMENSIONS = [
    {"name": "Independent-Interdependent", "ends": ("Independent", "Interdependent"),
     "question": "How do I derive my identity?",
     "left": ["Place great importance on individual identity", "Derive identity from personal choices and achievements",
              "Prefer acting on their own", "Tend to openly express opinions or disagreement"],
     "right": ["Place great importance on group harmony and cooperation", "Derive identity from group affiliation",
               "Feel a sense of duty, obligation, and loyalty to ascribed groups", "Tend to collaborate well with others"],
     "example": "Asked to recommend a process improvement, do you put forward your own ideas, perhaps after "
                "conferring with one or two others, or first speak with everyone so all views are reflected?"},
    {"name": "Egalitarianism-Status", "ends": ("Egalitarianism", "Status"),
     "question": "What is my preference for how my group should be structured and how power should be distributed?",
     "left": ["Be comfortable challenging the views of superiors", "Be flexible regarding roles", "Treat everyone much the same",
              "Assume power should be shared broadly among a group", "Tend to pay little attention to issues of status and position"],
     "right": ["Prefer not to challenge those above them", "Be deferential to superiors",
               "Adapt their behavior depending on relative status",
               "Assume power should be reserved for a few members of a group", "Appreciate the importance of status and hierarchy"],
     "example": "In a meeting where the number two keeps referring to the boss, do you talk to whoever has the "
                "information you need, or defer to rank and title?"},
    {"name": "Risk-Certainty", "ends": ("Risk", "Certainty"),
     "question": "How do I make decisions in uncertain or ambiguous situations?",
     "left": ["Prefer rapid decision making and quick results", "Place great importance on flexibility and initiative",
              "Value speed over thoroughness", "Can make the rules as they go", "Comfortable making mistakes; 'fail fast'"],
     "right": ["Spend significant time on background research", "Establish proper procedures before starting a project",
               "Value thoroughness over speed", "Need to know the rules", "Mistakes are to be avoided"],
     "example": "Asked to commit to a production goal by month end, do you make an approximate guess and aim high, "
                "or ask for more information, more time and more people to consult?"},
    {"name": "Direct-Indirect", "ends": ("Direct", "Indirect"),
     "question": "How do I communicate requests, tasks, and feedback?",
     "left": ["Come to the point quickly", "Be forthright in asking questions in most settings",
              "Feel comfortable disagreeing with others and giving them feedback", "Give negative feedback directly",
              "'Yes' means yes; it's OK to say 'no'"],
     "right": ["Spend time explaining background and context before coming to the point", "Avoid giving feedback publicly",
               "Express disagreement in subtle ways", "Give negative feedback indirectly",
               "'Yes' does not always mean yes; it's often not acceptable to say 'no'"],
     "example": "When there are complaints about a colleague's work, do you raise them right away, or take the "
                "person to lunch and see how things are going before bringing anything up?"},
    {"name": "Task-Relationship", "ends": ("Task", "Relationship"),
     "question": "When working on new projects, do I prefer to address tasks or relationships first?",
     "left": ["Move quickly to tasks; get to know people later", "Trust is built by reaching goals on schedule",
              "Time is generally fixed and controlled"],
     "right": ["Time spent building relationships is key to achieving good results",
               "Trust is built by developing close, personal relationships", "Time tends to be fluid and flexible"],
     "example": "Meeting a new client over lunch, do you start on business once introductions are over, or spend "
                "the meal getting to know them?"},
]

# Key points from the FAQ for teams.
FAQ_POINTS = [
    "The Profile is an awareness-building tool about style differences; it is meant to start discussions about "
    "how our preferred styles affect others and how we can collaborate better.",
    "No place on a scale is better than another; different profiles help in different situations.",
    "Diverse styles are an asset when managed well and when people whose style differs from the group norm feel "
    "supported: it helps avoid groupthink and spot issues that matter to other stakeholders.",
    "A team that is similar on many dimensions is not a problem, but be aware of what it may miss. A team toward "
    "Risk or Task may want to take care not to move faster than is prudent, and to involve people sooner. A team "
    "toward Interdependent or Certainty may want to take care not to spend so long getting agreement on every "
    "detail that action is seriously delayed.",
    "Nobody has to change who they are. Style switching means expanding your repertoire: for example, someone "
    "direct gives more background before a request, and someone indirect says explicitly what they want and why.",
]

_advice = None


def advice():
    global _advice
    if _advice is None:
        _advice = json.loads((HERE / "profile_advice.json").read_text())
    return _advice


def advice_for(dim, side, limit=4):
    """Advice for working with people toward one end of a dimension (side 0 left, 1 right, "middle")."""
    data = advice()
    tips = [f"[{c['topic']}] {c['advice']}" for c in data["comparisons"] if c["dim"] == dim and c["side"] == side]
    tips += [g["advice"] for g in data["general"] if g["dim"] == dim and g["side"] == side]
    return tips[:limit]


def dimension_brief(dims=range(5)):
    """The dimension descriptions as plain text, for a prompt."""
    out = []
    for d in dims:
        D = DIMENSIONS[d]
        a, b = D["ends"]
        out.append(f"{D['name']} ({D['question']})\n  {a}: " + "; ".join(D["left"]) +
                   f"\n  {b}: " + "; ".join(D["right"]) + f"\n  Workplace example: {D['example']}")
    return "\n".join(out)
