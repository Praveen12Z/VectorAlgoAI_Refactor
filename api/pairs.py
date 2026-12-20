"""Bounded two-edit search over reviewed variations. No market data or P&L here."""
from itertools import combinations
import re

MAX_PAIRS = 3
TREND = "EMA50 confirmation · long above, short below"


def trend_filter(text):
    """Apply the trend check to every OR branch. Leave exit and risk lines verbatim."""
    def edit(m):
        op = ">" if m[2].lower() == "long" else "<"
        branches = re.split(r"(?i)\bor\b", m[3])
        return m[1] + " or ".join(f"{part.strip()} and close {op} EMA50" for part in branches)
    return re.sub(r"(?im)((?:^|[;\n])[ \t]*(long|short)[ \t]*:[ \t]*)([^;\n]+)", edit, text)


def confirmations(idea):
    if not re.search(r"(?i)\bema\s*\(?50\b", idea.text):
        text = trend_filter(idea.text)
        if text != idea.text and len(text) <= 1500:
            yield TREND, {"text": text}
    if idea.session == "Any" and idea.timeframe != "1d":
        for session in ("London", "New York", "Tokyo"):
            yield "Entry opens in "+session, {"session": session}


def numeric_edit(original, variant):
    # Compare complete numeric tokens, never splice a shared prefix of two edits.
    split = r"(\d+(?:\.\d+)?)"
    before, after = re.split(split, original), re.split(split, variant)
    if len(before) != len(after):
        return None
    diff = [i for i, pair in enumerate(zip(before, after)) if pair[0] != pair[1]]
    if len(diff) != 1 or diff[0] % 2 != 1:
        return None
    return diff[0], after[diff[0]]


def combine(original, a, b):
    if a.keys().isdisjoint(b):
        return {**a, **b}
    if set(a) != {"text"} or set(b) != {"text"}:
        return None
    replacements = {}
    trend = False
    for patch in (a, b):
        if patch["text"] == trend_filter(original) and patch["text"] != original:
            if trend:
                return None
            trend = True
            continue
        change = numeric_edit(original, patch["text"])
        if not change or change[0] in replacements:
            return None
        replacements[change[0]] = change[1]
    parts = re.split(r"(\d+(?:\.\d+)?)", original)
    for index, value in replacements.items():
        parts[index] = value
    text = "".join(parts)
    if trend:
        text = trend_filter(text)
    if len(text) <= 1500:
        return {"text": text}
    return None


def schedule(text, singles):
    # Freeze order before scoring. Pair highest-ranked edits first.
    result = []
    seen = set()
    for i, j in combinations(range(len(singles)), 2):
        a, b = singles[i], singles[j]
        patch = combine(text, a[1], b[1])
        if not patch or tuple(sorted(patch.items())) in seen:
            continue
        seen.add(tuple(sorted(patch.items())))
        result.append((f"{a[0]} + {b[0]}", patch, (i, j)))
        if len(result) == MAX_PAIRS:
            break
    return result
