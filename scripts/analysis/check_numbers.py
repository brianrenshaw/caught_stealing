"""Check that every number in a draft came from the facts brief.

The Analysis-post workflow splits the work: numbers are computed in code and
frozen into a facts brief, then a writer model turns the brief into prose. That
handoff is the one place a verified number can silently become a wrong one, and
every published error in this project's history has been a number that moved
between steps and changed on the way.

This gate closes that. It extracts every numeric token from the draft and reports
the ones that do not appear in the brief. An unmatched token is a number the
writer produced rather than received, which means it was computed, rounded,
derived, or invented, and all four are forbidden.

False positives are expected and cheap: an unmatched token is a prompt to look,
not proof of an error. A missed hallucination is the expensive direction, so the
extraction is deliberately greedy.

Usage:
    uv run python -m scripts.analysis.check_numbers draft.md facts.md
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Spelled-out numbers get normalized to digits so "Twenty-nine runs" in the prose
# matches "29" in the brief. Beat-writer style spells out small numbers constantly,
# so without this the report is nothing but noise.
UNITS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
# Ordinals name innings and league placements, not quantities, but they still
# carry claims ("fourth worst", "the seventh inning"), so they are normalized too.
ORDINALS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "thirteenth": 13,
    "fourteenth": 14,
    "fifteenth": 15,
    "sixteenth": 16,
    "seventeenth": 17,
    "eighteenth": 18,
    "nineteenth": 19,
    "twentieth": 20,
    "thirtieth": 30,
}

_COMPOUND = re.compile(
    r"\b(" + "|".join(TENS) + r")[-\s](" + "|".join(list(UNITS) + list(ORDINALS)) + r")\b",
    re.IGNORECASE,
)
_WORD = re.compile(
    r"\b(" + "|".join(list(UNITS) + list(TENS) + list(ORDINALS)) + r")\b",
    re.IGNORECASE,
)
# A markdown link's URL, which carries MLBAM ids that are not claims about baseball.
_URL = re.compile(r"\]\((?:[^()]|\([^()]*\))*\)")
_IMG = re.compile(r"^!\[.*$", re.MULTILINE)


# Phrases where a number word is a unit or a fraction rather than a claim. Left in,
# these fire on every pitching post ("per nine" alone appears beside every rate
# stat), and a gate that cries wolf every run is a gate nobody reads.
_IDIOM = re.compile(
    r"""
      \bper\s+nine(\s+innings)?\b
    | \b(a|one)\s+(third|quarter|half)\s+of\b
    | \b(two|three)\s+(thirds|quarters)\b
    | \bone\s+of\s+(the|his|those)\b
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _spell_out(text: str) -> str:
    """Rewrite spelled-out numbers as digits so they compare against the brief."""
    text = _IDIOM.sub(" ", text)

    def compound(m: re.Match) -> str:
        tens = TENS[m.group(1).lower()]
        rest = m.group(2).lower()
        return str(tens + (UNITS.get(rest) or ORDINALS.get(rest, 0)))

    def word(m: re.Match) -> str:
        w = m.group(1).lower()
        val = UNITS.get(w)
        if val is None:
            val = TENS.get(w)
        if val is None:
            val = ORDINALS.get(w)
        return str(val)

    return _WORD.sub(word, _COMPOUND.sub(compound, text))


# Ordered so the greediest pattern wins: "43 2/3" must not decompose into 43, 2, 3.
_TOKEN = re.compile(
    r"""
    (?P<mixed>\d+\s+\d/\d)          # 43 2/3
  | (?P<record>\d+-\d+)             # 66-64, 53-8, a final score
  | (?P<dec>\d*\.\d+)               # 4.68, .289
  | (?P<int>\d+)                    # 56
    """,
    re.VERBOSE,
)


def tokens(text: str, *, strip_urls: bool = True) -> list[str]:
    """Every numeric token in `text`, normalized for comparison."""
    if strip_urls:
        text = _IMG.sub("", text)
        text = _URL.sub("]()", text)
    text = _spell_out(text.replace(",", ""))
    out: list[str] = []
    for m in _TOKEN.finditer(text):
        raw = m.group(0)
        if m.lastgroup == "mixed":
            raw = re.sub(r"\s+", " ", raw)
        elif m.lastgroup == "dec":
            # ".289" and "0.289" are the same claim written two ways.
            raw = raw.lstrip("0") if raw.startswith("0.") else raw
        out.append(raw)
    return out


def _variants(tok: str) -> set[str]:
    """Forms of `tok` that mean the same number, for a forgiving match."""
    v = {tok}
    if tok.startswith("."):
        v.add("0" + tok)
    if tok.startswith("0."):
        v.add(tok[1:])
    if "-" in tok:
        # A record or score also matches when the brief lists its halves.
        v.add(tok)
    return v


def check(draft: Path, facts: Path, *, ignore: set[str]) -> list[tuple[str, int, str]]:
    """Return (token, count, sample line) for draft numbers absent from the brief."""
    facts_text = facts.read_text(encoding="utf-8")
    known = set(tokens(facts_text, strip_urls=False))
    for tok in list(known):
        known |= _variants(tok)
    # A record in the brief vouches for its own halves: "66-64" covers 66 and 64.
    for tok in list(known):
        if "-" in tok and all(p.isdigit() for p in tok.split("-")):
            known |= set(tok.split("-"))

    draft_text = draft.read_text(encoding="utf-8")
    lines = draft_text.split("\n")
    seen: dict[str, tuple[int, str]] = {}
    counts: dict[str, int] = {}
    for i, line in enumerate(lines, 1):
        for tok in tokens(line):
            if tok in ignore or any(v in known for v in _variants(tok)):
                continue
            counts[tok] = counts.get(tok, 0) + 1
            seen.setdefault(tok, (i, line.strip()))
    return [(t, counts[t], f"line {seen[t][0]}: {seen[t][1][:110]}") for t in sorted(counts)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("draft", type=Path, help="prose draft to check")
    ap.add_argument("facts", type=Path, help="facts brief the numbers must come from")
    ap.add_argument(
        "--ignore",
        default="",
        help="comma-separated tokens to skip, for figures the brief legitimately omits",
    )
    args = ap.parse_args()

    for p in (args.draft, args.facts):
        if not p.exists():
            print(f"missing file: {p}", file=sys.stderr)
            raise SystemExit(2)

    ignore = {t.strip() for t in args.ignore.split(",") if t.strip()}
    # Calendar years are never a claim the brief needs to vouch for.
    ignore |= {str(y) for y in range(2015, 2036)}

    unmatched = check(args.draft, args.facts, ignore=ignore)
    if not unmatched:
        n = len(set(tokens(args.draft.read_text(encoding="utf-8"))))
        print(f"OK: every one of {n} distinct numbers in {args.draft.name} traces to the brief")
        return

    print(f"{len(unmatched)} number(s) in {args.draft.name} do not appear in {args.facts.name}:\n")
    for tok, count, sample in unmatched:
        times = "once" if count == 1 else f"{count} times"
        print(f"  {tok:>10}  ({times})  {sample}")
    print(
        "\nEach one was produced by the writer rather than received from the brief.\n"
        "Resolve every line: add the figure to the brief once it is computed, or cut it."
    )
    raise SystemExit(1)


if __name__ == "__main__":
    main()
