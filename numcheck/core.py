"""Find the figures in a text and check each one against source documents.

Each figure (a number with its unit and scale: "40%", "€4.2 million", "1,250 jobs",
"2019") ends up in one of four states:

- exact:    the same value appears in a source
- rounded:  a source value rounds to the figure as written ("40%" for 39.6%)
- approx:   the figure is hedged ("about", "more than", "rund") and a source value
            fits the hedge within 10%
- missing:  no source value fits; the closest values of the same kind are listed
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field

STATES = ("exact", "rounded", "approx", "missing")
HEDGE_RANGE = 0.10
ROUND_INT = 0.025  # "40,000" may stand for a value within 2.5% when it ends in zeros

SCALES = {
    "thousand": 1e3, "k": 1e3, "tsd": 1e3, "tausend": 1e3,
    "million": 1e6, "millions": 1e6, "m": 1e6, "mn": 1e6, "mio": 1e6, "millionen": 1e6,
    "billion": 1e9, "billions": 1e9, "bn": 1e9, "b": 1e9, "mrd": 1e9, "milliarde": 1e9, "milliarden": 1e9,
    "trillion": 1e12, "trillions": 1e12, "tn": 1e12, "billionen": 1e12,
}
CURRENCY = {"€": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR",
            "$": "USD", "usd": "USD", "dollar": "USD", "dollars": "USD", "us$": "USD",
            "£": "GBP", "gbp": "GBP", "pound": "GBP", "pounds": "GBP"}
PERCENT = {"%", "percent", "per cent", "prozent", "pct"}
POINTS = {"percentage points", "percentage point", "prozentpunkte", "prozentpunkten", "pp"}
HEDGES = {
    "above": ("about", "around", "approximately", "roughly", "some", "nearly", "almost", "close to",
              "rund", "etwa", "ungefähr", "circa", "ca.", "fast", "knapp", "beinahe"),
    "more": ("more than", "over", "above", "at least", "upwards of", "mehr als", "über", "mindestens"),
    "less": ("less than", "fewer than", "under", "below", "up to", "weniger als", "unter", "bis zu", "höchstens"),
}

_GERMAN = re.compile(r"\b(der|die|das|und|nicht|ist|mit|für|auf|dem|den|von)\b", re.I)
_ENGLISH = re.compile(r"\b(the|and|not|is|with|for|on|of|to|that)\b", re.I)
_URL = re.compile(r"https?://\S+|\]\([^)]*\)|`[^`]*`")
_UNIT_WORDS = sorted(
    [re.escape(w) for w in [*SCALES, *PERCENT, *POINTS, *CURRENCY]], key=len, reverse=True)
_SUFFIX = re.compile(r"\s*(" + "|".join(_UNIT_WORDS) + r")(?:(?<=mio|mrd|tsd)\.)?(?![\w])", re.I)
_VULGAR = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}
# "4¼", "4 ¼", "4-1/4", "4 1/4" after a whole number; "1/4" or "¼" on their own
_FRACTION = re.compile(r"[ \u00a0-]?([¼½¾⅛⅜⅝⅞])|[ \u00a0-]([1357])/([248])(?![\d/])")
_LONE_FRACTION = re.compile(r"(?<![\w.,/\-])(?:([¼½¾⅛⅜⅝⅞])|([1357])/([248]))(?![\d/])")
_PREFIX = re.compile(r"(€|\$|£|us\$|eur|usd|gbp)\s*$", re.I)


def language(text: str) -> str:
    return "de" if len(_GERMAN.findall(text)) > len(_ENGLISH.findall(text)) else "en"


def _number_re(lang: str) -> re.Pattern:
    thou, dec = (r"\.", ",") if lang == "de" else (",", r"\.")
    return re.compile(
        rf"(?<![\w.,\-/])(\d{{1,3}}(?:(?:{thou}|[  ])\d{{3}})+|\d+)(?:{dec}(\d+))?(?!\d|[.,]\d)")


@dataclass
class Figure:
    text: str
    value: float
    kind: str          # number, percent, points, year, or a currency code
    decimals: int
    scale: float
    trailing_zeros: int
    hedge: str | None
    line: int
    context: str


@dataclass
class Result:
    figure: str
    line: int
    context: str
    state: str
    source: str | None = None
    found: str = ""
    found_context: str = ""
    closest: list[str] = field(default_factory=list)


@dataclass
class Report:
    results: list[Result]

    def count(self, state: str) -> int:
        return sum(r.state == state for r in self.results)

    @property
    def summary(self) -> dict[str, int]:
        return {"figures": len(self.results), **{s: self.count(s) for s in STATES}}

    def failed(self, fail_on: str = "missing") -> bool:
        bad = {"missing": ("missing",), "approx": ("approx", "missing"), "none": ()}[fail_on]
        return any(r.state in bad for r in self.results)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "results": [asdict(r) for r in self.results]}


def _context(text: str, start: int, end: int, width: int = 45) -> str:
    """The words around a figure, kept within its line and its sentence."""
    a = max(text.rfind("\n", 0, start) + 1, start - width)
    b = min(len(text), end + width)
    nl = text.find("\n", end)
    if nl != -1:
        b = min(b, nl)
    left, right = text[a:start], text[end:b]
    cut = max(left.rfind(". "), left.rfind("? "), left.rfind("! "))
    if cut != -1:
        left, a = left[cut + 2:], a + cut + 2
    m = re.search(r"[.?!](\s|$)", right)
    if m:
        right, b = right[:m.start() + 1], end + m.start() + 1
    if a > 0 and text[a - 1].isalnum() and " " in left:
        left = left[left.index(" ") + 1:]  # do not start mid-word
    lead = "\u2026" if a > 0 and text[a - 1] not in "\n" and not left[:1].isupper() else ""
    tail = "\u2026" if not right.endswith((".", "?", "!")) and b < len(text) and text[b:b + 1] != "\n" else ""
    return re.sub(r"\s+", " ", lead + left + text[start:end] + right + tail).strip()


def extract(text: str, lang: str = "auto") -> list[Figure]:
    """Figures in a text. Bare integers below 10 and list markers are skipped."""
    if lang == "auto":
        lang = language(text)
    clean = _URL.sub(lambda m: " " * len(m.group(0)), text)
    found = []
    spans = []  # (start, end, whole digits as written, fractional digits, value)
    for m in _number_re(lang).finditer(clean):
        if spans and m.start() < spans[-1][1]:
            continue  # the "1" of "4 1/4"
        whole, frac = m.group(1), m.group(2) or ""
        digits = re.sub(r"\D", "", whole)
        value, end = float(digits + ("." + frac if frac else "")), m.end()
        f = None if frac else _FRACTION.match(clean, end)
        if f:
            part = _VULGAR[f.group(1)] if f.group(1) else int(f.group(2)) / int(f.group(3))
            if part < 1:
                value, end = value + part, f.end()
                frac = f"{part:.3f}".rstrip("0")[2:]
        elif clean[end:end + 1] == "/" and digits in ("1", "3", "5", "7") and re.match(r"/[248](?![\d/])", clean[end:]) \
                and int(digits) < int(clean[end + 1]):
            frac = f"{int(digits) / int(clean[end + 1]):.3f}".rstrip("0")[2:]
            value, end, digits = int(digits) / int(clean[end + 1]), end + 2, "0"
        spans.append((m.start(), end, whole, digits, frac, value))
    for f in _LONE_FRACTION.finditer(clean):
        if any(a <= f.start() < b for a, b, *_ in spans):
            continue
        part = _VULGAR[f.group(1)] if f.group(1) else int(f.group(2)) / int(f.group(3))
        if part < 1:
            spans.append((f.start(), f.end(), "0", "0", f"{part:.3f}".rstrip("0")[2:], part))
    spans.sort()
    for start0, end, whole, digits, frac, value in spans:
        m_end = end
        if clean[end:end + 1].isalpha() and not _SUFFIX.match(clean, end):
            continue  # part of a word or code: "5G", "COVID19x", "3rd"
        line_start = clean.rfind("\n", 0, start0) + 1
        if not clean[line_start:start0].strip(" #>*-") and clean[end:end + 1] in (".", ")"):
            continue  # "1." or "2)" at the start of a line
        kind, scale, unit_text = "number", 1.0, ""
        prefix = _PREFIX.search(clean[max(0, start0 - 4):start0])
        if prefix:
            kind = CURRENCY[prefix.group(1).lower()]
        for _ in range(2):  # e.g. "4.2 million euros"
            s = _SUFFIX.match(clean, end)
            if not s:
                break
            word = s.group(1).lower()
            if word in SCALES:
                if word in ("m", "b", "k") and clean[s.start():s.end()].startswith(" "):
                    break  # "5 m" is metres, "5 k" is ambiguous; only "5m", "5k" count
                factor = SCALES[word]
                if word == "billion" and lang == "de":
                    factor = 1e12
                if scale != 1.0:
                    break
                scale = factor
            elif word in PERCENT:
                kind = "percent"
            elif word in POINTS:
                kind = "points"
            elif word in CURRENCY:
                kind = CURRENCY[word]
            end = s.end()
            unit_text = clean[m_end:end]
        if kind == "number" and scale == 1.0 and not frac:
            if len(digits) == 4 and 1800 <= value <= 2100 and digits == whole:
                kind = "year"
            elif value < 10:
                continue
        before = clean[max(0, start0 - 25):start0].lower()
        if prefix:
            before = before[: len(before) - len(prefix.group(0))]
        hedge = next((h for h, words in HEDGES.items()
                      if any(re.search(rf"(?<!\w){re.escape(w)}\s*$", before.rstrip()) for w in words)), None)
        start = start0 - (len(prefix.group(0)) if prefix else 0)
        found.append(Figure(
            text=text[start:end].strip(), value=value * scale, kind=kind, decimals=len(frac), scale=scale,
            trailing_zeros=0 if frac else len(digits) - len(digits.rstrip("0")),
            hedge={"above": "about"}.get(hedge, hedge), line=text.count("\n", 0, start0) + 1,
            context=_context(text, start, end)))
    return found


def _compatible(a: Figure, b: Figure) -> bool:
    if a.kind == b.kind:
        return True
    money = {"EUR", "USD", "GBP"}
    return (a.kind in money and b.kind == "number") or (b.kind in money and a.kind == "number")


def _rounding(fig: Figure) -> float:
    """How far a source value may sit from the figure and still round to it as written."""
    if fig.decimals:
        return fig.scale * 10 ** -fig.decimals / 2
    if fig.trailing_zeros:
        return min(fig.scale * 10 ** fig.trailing_zeros / 2, ROUND_INT * fig.value)
    if fig.scale > 1:  # "4 million": accept 3.8 to 4.2 million, not anything from 3.5
        return min(fig.scale / 2, 0.05 * fig.value)
    return 0.5


def judge(fig: Figure, src: Figure) -> str | None:
    if not _compatible(fig, src):
        return None
    if math.isclose(fig.value, src.value, rel_tol=1e-9):
        return "exact"
    if fig.kind != "year" and abs(src.value - fig.value) <= _rounding(fig) + 1e-9 * fig.value:
        return "rounded"
    if fig.hedge and fig.value:
        ratio = src.value / fig.value
        if fig.hedge == "about" and abs(ratio - 1) <= HEDGE_RANGE:
            return "approx"
        if fig.hedge == "more" and 1 < ratio <= 1 + HEDGE_RANGE:
            return "approx"
        if fig.hedge == "less" and 1 - HEDGE_RANGE <= ratio < 1:
            return "approx"
    return None


def check(text: str, sources: dict[str, str], lang: str = "auto") -> Report:
    """Check every figure in text against sources ({name: text})."""
    pool = [(name, f) for name, doc in sources.items() for f in extract(doc, lang)]
    rank = {s: i for i, s in enumerate(STATES)}
    results = []
    for fig in extract(text, lang):
        best: Result | None = None
        for name, src in pool:
            state = judge(fig, src)
            if state and (best is None or rank[state] < rank[best.state]):
                best = Result(fig.text, fig.line, fig.context, state, name, src.text, src.context)
                if state == "exact":
                    break
        if best is None:
            near = sorted((p for p in pool if _compatible(fig, p[1]) and p[1].value),
                          key=lambda p: abs(math.log(abs(p[1].value) / abs(fig.value))) if fig.value else 0)
            best = Result(fig.text, fig.line, fig.context, "missing",
                          closest=list(dict.fromkeys(f"{f.text} ({name}): {f.context}" for name, f in near))[:2])
        results.append(best)
    return Report(results)
