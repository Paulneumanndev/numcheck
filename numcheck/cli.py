"""Command line: numcheck check / numcheck eval."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, core, evals, sources

LABEL = {"exact": "exact", "rounded": "rounded", "approx": "hedged", "missing": "NO SOURCE"}


def render_text(report: core.Report, draft: str) -> str:
    out = []
    for r in report.results:
        out.append(f"{draft}:{r.line}  {LABEL[r.state]:<10}  {r.figure}   {r.context}")
        if r.state != "missing":
            if r.state != "exact":
                out.append(f"    source says {r.found} ({r.source}): {r.found_context}")
        else:
            out.extend(f"    nearest: {c}" for c in r.closest)
    s = report.summary
    out.append(f"\n{s['figures']} figures: {s['exact']} exact, {s['rounded']} rounded, "
               f"{s['approx']} hedged, {s['missing']} without a source")
    return "\n".join(out)


def render_markdown(report: core.Report, draft: str) -> str:
    s = report.summary
    cell = lambda t: t.replace("|", "\\|").replace("\n", " ")
    lines = [f"### Figure check: {draft}", "",
             f"{s['figures']} figures: {s['exact']} exact, {s['rounded']} rounded, {s['approx']} hedged, "
             f"**{s['missing']} without a source**", "",
             "| Line | Result | Figure | In the text | Source |", "|---:|---|---|---|---|"]
    for r in report.results:
        src = f"{r.found} in {r.source}" if r.source else "; ".join(r.closest[:1])
        lines.append(f"| {r.line} | {LABEL[r.state]} | {cell(r.figure)} | {cell(r.context)} | {cell(src)} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="numcheck", description="Check every figure in a text against its sources.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check the figures in a text against sources")
    c.add_argument("draft", help="text file to check, or - for stdin")
    c.add_argument("-s", "--source", action="append", required=True, help="source file or URL (repeatable)")
    c.add_argument("-f", "--format", choices=("text", "markdown", "json"), default="text")
    c.add_argument("--fail-on", choices=("missing", "approx", "none"), default="missing",
                   help="exit 1 on figures without a source (default), also on hedged ones, or never")
    c.add_argument("--lang", choices=("auto", "en", "de"), default="auto",
                   help="number format: en = 1,234.5  de = 1.234,5 (default: guess per text)")

    e = sub.add_parser("eval", help="share of unsupported figures per model over a JSONL file")
    e.add_argument("data", help="JSON Lines with output, sources and optional model, id")
    e.add_argument("--lang", choices=("auto", "en", "de"), default="auto")
    e.add_argument("--details", action="store_true", help="include every record in the JSON output")

    a = ap.parse_args(argv)
    if a.cmd == "check":
        text = sys.stdin.read() if a.draft == "-" else Path(a.draft).read_text(encoding="utf-8")
        report = core.check(text, sources.load_all(a.source), a.lang)
        name = "stdin" if a.draft == "-" else a.draft
        if a.format == "json":
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            print((render_markdown if a.format == "markdown" else render_text)(report, name))
        return 1 if report.failed(a.fail_on) else 0

    result = evals.run(a.data, a.lang)
    if not a.details:
        result.pop("records")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
