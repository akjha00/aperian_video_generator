"""Turn the GlobeSmart advice spreadsheets into studio/knowledge/profile_advice.json.

usage: python tools/import_docs.py "GlobeSmart Profile Advice.xlsx" "Profile Advice Comparisons.xlsx"

Needs openpyxl (pip install openpyxl). Run it again whenever the spreadsheets change.
"""
import json
import pathlib
import re
import sys

import openpyxl

OUT = pathlib.Path(__file__).resolve().parent.parent / "studio" / "knowledge" / "profile_advice.json"
POLES = {  # spelling used in the docs -> (dimension index, 0 left / 1 right)
    "independent": (0, 0), "interdependent": (0, 1), "egalitarian": (1, 0), "status": (1, 1),
    "risk": (2, 0), "certainty": (2, 1), "direct": (3, 0), "indirect": (3, 1), "task": (4, 0),
    "relationship": (4, 1), "results": (4, 0),
}
MIDDLE_RE = re.compile(r"(?:middle|center) of the (\w+)-(\w+) dimension", re.I)
POLE_RE = re.compile(r"\b(?:more|somewhat) (" + "|".join(sorted(POLES, key=len, reverse=True)) + r")[- ]?(?:oriented|focused)?\b",
                     re.I)


def clean(s):
    s = re.sub(r"<[^>]+>", "", str(s or ""))          # a few cells carry <strong> tags
    return re.sub(r"\s+", " ", s).strip()


def comparisons(path):
    out = []
    for ws in openpyxl.load_workbook(path, read_only=True).worksheets:
        for row in ws.iter_rows(min_row=3, max_col=3, values_only=True):
            pole, topic, advice = (clean(c) for c in row)
            if pole.lower() in POLES and advice:
                d, side = POLES[pole.lower()]
                out.append({"dim": d, "side": side, "pole": pole, "topic": topic, "advice": advice})
    return out


def general(path):
    out = []
    for row in openpyxl.load_workbook(path, read_only=True).active.iter_rows(max_col=1, values_only=True):
        text = clean(row[0])
        if not text:
            continue
        mid, m = MIDDLE_RE.search(text), POLE_RE.search(text)
        if mid:  # advice for people toward the middle of a dimension
            d, side = POLES.get(mid.group(2).lower(), (None, None))[0], "middle"
        elif m:
            d, side = POLES[m.group(1).lower()]
        else:
            d, side = None, None
        out.append({"dim": d, "side": side, "advice": text})
    return out


if __name__ == "__main__":
    adv, comp = sys.argv[1], sys.argv[2]
    data = {"source": ["GlobeSmart Profile Advice.xlsx", "Profile Advice Comparisons.xlsx"],
            "comparisons": comparisons(comp), "general": general(adv)}
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    tagged = sum(1 for g in data["general"] if g["dim"] is not None)
    print(f"{len(data['comparisons'])} topic tips, {len(data['general'])} general tips ({tagged} tied to a dimension)")
