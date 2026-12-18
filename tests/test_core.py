from pathlib import Path

from numcheck import check, extract
from numcheck import evals
from numcheck.cli import main

EX = Path(__file__).parent.parent / "examples"


def figs(text, lang="en"):
    return [(f.value, f.kind) for f in extract(text, lang)]


def test_extract_units_and_scales():
    got = figs("€4.2 million, 39.6%, 1,248 people, $3bn, 7.5 percentage points, in 2019")
    assert got == [(4.2e6, "EUR"), (39.6, "percent"), (1248, "number"), (3e9, "USD"), (7.5, "points"), (2019, "year")]


def test_german_format():
    got = figs("Der Umsatz lag bei 4,2 Mio. Euro, 1.248 Beschäftigte, 39,6 Prozent und 2 Billionen", "de")
    assert got == [(4.2e6, "EUR"), (1248, "number"), (39.6, "percent"), (2e12, "number")]


def test_language_guess():
    assert extract("Die Zahl der Fälle ist mit 1.248 gestiegen und nicht gesunken.")[0].value == 1248
    assert extract("The number of cases rose to 1,248 and did not fall.")[0].value == 1248


def test_skips_small_numbers_list_markers_urls():
    assert figs("1. First item\n2) second\nWe saw 3 cats at https://x.org/2024/123456") == []


def test_states():
    src = {"s": "Water losses fell to 39.6%. Revenue was €4.23 million. Staff: 1,248."}
    r = {x.figure: x.state for x in check("Losses were 40%. Revenue €4.23 million. About 1,300 staff. Revenue €5 million.", src).results}
    assert r["40%"] == "rounded"
    assert r["€4.23 million"] == "exact"
    assert r["1,300"] == "approx"
    assert r["€5 million"] == "missing"


def test_hedge_direction():
    src = {"s": "The plant has 1,248 workers."}
    assert check("more than 1,200 workers", src).results[0].state == "approx"
    assert check("fewer than 1,200 workers", src).results[0].state == "missing"


def test_percent_never_matches_plain_number():
    assert check("a 40% rise", {"s": "40 trucks arrived"}).results[0].state == "missing"


def test_example_draft():
    src = {"source.txt": (EX / "source.txt").read_text()}
    got = [(r.figure, r.state) for r in check((EX / "draft.md").read_text(), src).results]
    assert got == [("€4.2 million", "rounded"), ("1,200", "approx"), ("40%", "rounded"),
                   ("€1.2 million", "missing"), ("7.5 percentage points", "exact"), ("2024", "missing")]


def test_cli_and_eval(capsys):
    args = ["check", str(EX / "draft.md"), "-s", str(EX / "source.txt")]
    assert main(args) == 1
    assert main(args + ["--fail-on", "none", "-f", "markdown"]) == 0
    res = evals.run(str(EX / "runs.jsonl"))
    assert res["models"]["model-a"]["unsupported_rate"] == 0.0
    assert res["models"]["model-b"]["unsupported_rate"] == 0.5  # the year matches, the revenue does not


def test_fractions():
    src = {"s": "The Committee raised the target range by 1/4 percentage point to 4 to 4-1/4 percent. "
                "Rates rose ½ percent last year."}
    for draft in ("The range is now 4.25 percent.", "The range is now 4¼ percent.",
                  "A rise of 0.25 percentage points.", "A rise of ¼ percentage point.",
                  "Rates rose 0.5 percent.", "The range is 4 1/4 percent."):
        r = check(draft, src).results
        assert len(r) == 1 and r[0].state == "exact", (draft, r)
    assert check("The range is now 4.5 percent.", src).results[0].state == "missing"
    assert [f.value for f in extract("open 24/7, on 1/2/2026")] == [24]  # dates are not fractions
