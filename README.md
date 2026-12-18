# numcheck

[![PyPI](https://img.shields.io/pypi/v/numcheck)](https://pypi.org/project/numcheck/) [![tests](https://github.com/Paulneumanndev/numcheck/actions/workflows/tests.yml/badge.svg)](https://github.com/Paulneumanndev/numcheck/actions/workflows/tests.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![No dependencies](https://img.shields.io/badge/dependencies-none-lightgrey)

Catch wrong and invented figures. `numcheck` finds every number in a text (amounts, percentages, counts, years) and checks whether a source document backs it up, allowing for rounding and for hedges like "about" or "more than".

Language models are bad at numbers in a quiet way: 812,000 becomes 1.2 million, a year shifts by one, a percentage loses its decimal and gains a point. Read fast, the text still sounds right.

```
$ numcheck check draft.md -s report.txt
draft.md:3  rounded     €4.2 million   Revenue climbed to €4.2 million last year, the report shows.
    source says €4.23 million (report.txt): Revenue rose to €4.23 million in 2025, up from €3.9 million a year earlier…
draft.md:3  hedged      1,200   The company now has more than 1,200 employees.
    source says 1,248 (report.txt): The utility employed 1,248 people at year end.
draft.md:5  rounded     40%   Around 40% of the water is still lost in the network.
    source says 39.6% (report.txt): Water losses in the network fell to 39.6% of supply.
draft.md:5  NO SOURCE   €1.2 million   The northern pipeline cost €1.2 million.
    nearest: €812,000 (report.txt): Investment in the northern pipeline totalled €812,000.
    nearest: €3.9 million (report.txt): …rose to €4.23 million in 2025, up from €3.9 million a year earlier.
draft.md:7  exact       7.5 percentage points   Complaints fell by 7.5 percentage points since 2024.
draft.md:7  NO SOURCE   2024   …fell by 7.5 percentage points since 2024.
    nearest: 2025 (report.txt): Annual report 2025, municipal utilities
    nearest: 2025 (report.txt): Revenue rose to €4.23 million in 2025, up from €3.9 million a year earlier.

6 figures: 1 exact, 2 rounded, 1 hedged, 2 without a source
```

## What it checks

| Result | Meaning |
|---|---|
| exact | the same value appears in a source |
| rounded | a source value rounds to the figure as written: 40% for 39.6%, €4.2 million for €4.23 million |
| hedged | the text says "about", "more than", "less than" (or "rund", "mehr als", "unter") and a source value fits within 10%, in the right direction |
| NO SOURCE | no source value fits; the two closest values of the same kind are shown |

- Understands units and scales: `€4.2m`, `$3bn`, `1,248`, `39.6%`, `7.5 percentage points`, `4,2 Mio. Euro`, `2 Milliarden`.
- Fractions as central banks write them: `4¼ percent`, `4-1/4 percent` and `1/4 percentage point` match `4.25` and `0.25`.
- English and German number formats (`1,234.5` and `1.234,5`), guessed per text or set with `--lang`. German *Billion* is read as 10¹².
- Percent never matches a plain number, percentage points never match percent, years only match years.
- Skips list markers, numbers inside words and links, and bare numbers below 10.
- No dependencies, standard library only.

## Install

```bash
pip install numcheck
```

## Use

```bash
numcheck check article.md -s report.txt -s https://example.org/statistics.html
numcheck check article.md -s report.txt -f markdown     # table for a pull request comment
numcheck check article.md -s report.txt -f json         # for scripts
cat answer.txt | numcheck check - -s retrieved.txt
```

Exit code 1 when a figure has no source. `--fail-on approx` also fails on hedged figures, `--fail-on none` never fails.

### In Python

```python
from numcheck import check

report = check(model_answer, {"doc-1": retrieved_text})
unsupported = [r for r in report.results if r.state == "missing"]
```

### Measure models: `numcheck eval`

Share of figures without a source, per model, from a JSON Lines file:

```json
{"id": "q1", "model": "model-a", "output": "Revenue rose to €4.23 million in 2025.", "sources": ["report.txt"]}
```

```bash
numcheck eval runs.jsonl
```

Each model gets counts per result and an `unsupported_rate` (figures without a source / all figures). `sources` entries can be file paths, URLs or the text itself.

### GitHub Action

```yaml
- uses: Paulneumanndev/numcheck@v0.1.0
  with:
    draft: content/article.md
    sources: |
      data/annual-report.txt
```

The result table lands in the job summary.

## Limits

- It checks that a value exists in the sources, not that it is used for the right thing. "1,248 employees" passes if 1,248 appears anywhere, even as a number of customers. The context shown next to each match is there so a person can check that.
- Derived figures fail: if the text says "up 8%" and the source only has both raw values, numcheck reports no source.
- Numbers written as words ("twelve") are not read.
- Pairs well with [misquote](https://github.com/Paulneumanndev/misquote), which does the same for quotations.

## Tests

```bash
pip install -e ".[dev]" && pytest
```

## License

MIT
