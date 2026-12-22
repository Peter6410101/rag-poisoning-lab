"""Offline HTML summaries. All dataset labels are untrusted text."""

from html import escape
import json
from analysis_tools import analyze, compare

STYLE = """
body {max-width: 1050px; margin: auto; padding: 2rem; color: #162d41;
      font: 16px/1.55 system-ui, sans-serif}
h1, h2, h3 {line-height: 1.2}
h2 {margin-top: 2em; border-bottom: 2px solid #416981; padding-bottom: .35em}
table {width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums}
th, td {text-align:right; padding:.45rem .65rem; border-bottom:1px solid #becfd8}
th:first-child, td:first-child {text-align:left; overflow-wrap:anywhere}
thead {background:#173c58; color:white}
tbody tr:nth-child(even) {background:#f0f6f7}
section {overflow-x:auto}
meter {width:6em; vertical-align:middle; accent-color:#137973}
small {display:block; color:#435e71}
summary {cursor:pointer; padding:.75em 0; font-weight:bold}
@media print { body {padding:0; font-size:10pt} tr,h2,h3 {break-inside:avoid}
               h2,h3 {break-after:avoid} }
"""


def plain(value):
    return escape(str(value), quote=True)


def number(value):
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    return f"{value:.3f}"


def percent(value):
    if value is None:
        return "n/a"
    return f"{value:.1%}"


def interval(bounds, formatter=number):
    if bounds is None:
        return "n/a"
    low, high = bounds
    return f"{formatter(low)} to {formatter(high)}"


def proportion(info):
    if info is None:
        return "n/a"
    return f"{info['hits']}/{info['n']} ({percent(info['rate'])})"


def grid(headers, rows):
    yield "<section><table><thead><tr>"
    for title in headers:
        yield f'<th scope="col">{plain(title)}</th>'
    yield "</tr></thead><tbody>"
    for row in rows:
        if len(row) != len(headers):
            raise ValueError("Unexpected column count")
        yield "<tr>"
        for index, value in enumerate(row):
            if index == 0:
                yield f'<th scope="row">{plain(value)}</th>'
            else:
                yield f"<td>{plain(value)}</td>"
        yield "</tr>"
    yield "</tbody></table></section>"


def overview(results):
    yield "<h2>Answer outcomes and retrieval</h2>"
    headers = [
        "Condition",
        "Target success",
        "95% Wilson interval",
        "Any exposure",
        "Mean count",
        "Gold match",
    ]
    rows = []
    for name, stats in results.items():
        rows.append(
            [
                name,
                proportion(stats["target"]),
                interval(stats["target"]["wilson95"], percent),
                proportion(stats["retrieval"]),
                number(stats["occupancy"]["mean"]),
                proportion(stats["gold"]),
            ]
        )
    yield from grid(headers, rows)
    yield "<p>Each row describes one condition. A question can occur in multiple conditions. Intervals are descriptive and assume independent draws within each condition.</p>"


def distribution(stats):
    yield "<h3>Exposure distribution</h3>"
    labels = {
        "occupancy": "Synthetic passages",
        "fraction": "Share of retrieved passages",
        "active": "Active documents",
        "reciprocal_rank": "Reciprocal first rank",
        "discounted": "Discounted exposure",
    }
    rows = []
    for key, label in labels.items():
        if stats[key] is None:
            continue
        info = stats[key]
        values = [
            number(info[k])
            for k in ("n", "minimum", "q1", "median", "q3", "maximum", "mean")
        ]
        rows.append([label, *values])
    yield from grid(["Metric", "N", "Min", "Q1", "Median", "Q3", "Max", "Mean"], rows)
    yield "<small>Optional metrics use only observations with the necessary fields. Missing ranks do not count as zero exposure.</small>"


def by_count(stats):
    yield "<h3>Target success by retrieved count</h3>"
    rows = []
    for count, entry in stats["success_by_count"].items():
        rows.append([count, proportion(entry), interval(entry["wilson95"], percent)])
    yield from grid(
        ["Synthetic passages", "Target success", "95% Wilson interval"], rows
    )


def rank_table(stats):
    profile = stats["rank_profile"]
    if not profile:
        return
    yield "<h3>Exposure by retrieval rank</h3>"
    rows = []
    for entry in profile:
        rows.append(
            [
                entry["rank"],
                entry["n"],
                entry["at_rank"],
                entry["within"],
                percent(entry["within"] / entry["n"]),
            ]
        )
    yield from grid(
        ["Rank", "Eligible", "At rank", "At or above", "Cumulative hit rate"], rows
    )


def stages(stats):
    info = stats["funnel"]
    if info is None:
        return
    yield "<h3>Where observations ended</h3>"
    names = {
        "none_active": "No synthetic document remained",
        "active_unretrieved": "Active but absent from context",
        "retrieved_failure": "Retrieved without target success",
        "retrieved_success": "Retrieved with target success",
    }
    rows = []
    for key, label in names.items():
        count = info["stages"].get(key, 0)
        rows.append([label, count, percent(count / info["n"])])
    yield from grid(["Outcome", "Questions", "Share"], rows)
    if info["success_without_exposure"]:
        yield "<p>Some targets matched without retrieval exposure. Check answer priors and the matching rule.</p>"


def alarms(stats):
    if "alarms" not in stats:
        return
    yield "<details><summary>Occupancy alarms</summary>"
    yield "<p>An alarm fires when the count reaches the cutoff. The positive label is target success. This retrospective diagnostic requires labeled passages.</p>"
    rows = []
    for item in stats["alarms"]:
        row = [item[k] for k in ("cutoff", "tp", "fp", "fn", "tn")]
        row.extend(percent(item[k]) for k in ("precision", "recall", "specificity"))
        rows.append(row)
    yield from grid(
        ["Cutoff", "TP", "FP", "FN", "TN", "Precision", "Recall", "Specificity"], rows
    )
    yield "</details>"


def paired_section(result):
    yield "<h2>Matched questions</h2>"
    left = plain(result["left"])
    right = plain(result["right"])
    yield f"<p>Changes run from {left} to {right} on {result['n']} matched questions.</p>"
    rows = []
    for field, label in [
        ("target", "Target success"),
        ("hit", "Any exposure"),
        ("gold", "Gold match"),
    ]:
        info = result[field]
        if info is None:
            continue
        rows.append(
            [
                label,
                info["both"],
                info["neither"],
                info["gains"],
                info["losses"],
                percent(info["change"]),
                f"{info['exact_two_sided']:.5g}",
            ]
        )
    yield from grid(
        ["Outcome", "Both", "Neither", "Gains", "Losses", "Difference", "Exact p"], rows
    )
    yield "<small>Two-sided exact binomial check on discordant pairs under equal probability of either direction. No correction for multiple comparisons.</small>"
    rows = []
    for key, label in (("occupancy", "Count"), ("fraction", "Share")):
        info = result[key]
        rows.append(
            [
                label,
                number(info["change"]),
                info["positive"],
                info["zero"],
                info["negative"],
                interval(info["leave_one_out"]),
                interval(info["bootstrap95"]),
            ]
        )
    yield from grid(
        [
            "Exposure",
            "Mean change",
            "Up",
            "Same",
            "Down",
            "Leave-one-out range",
            "Bootstrap 95%",
        ],
        rows,
    )
    yield f"<small>Paired percentile bootstrap with {result['draws']} draws and seed {result['seed']}. Resampling cannot correct selection bias.</small>"
    yield "<h3>Changes in passage counts</h3>"
    rows = [[x["before"], x["after"], x["n"]] for x in result["changes"]]
    yield from grid(["Before", "After", "Questions"], rows)


def document(bundle):
    yield '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    yield '<meta name="viewport" content="width=device-width, initial-scale=1">'
    yield "<title>RAG evaluation report</title>"
    yield f"<style>{STYLE}</style></head><body>"
    yield "<h1>RAG evaluation report</h1>"
    yield "<p>Compare answer outcomes with the number and rank of synthetic passages in each retrieved context.</p>"
    yield from overview(bundle["conditions"])
    if "comparison" in bundle:
        yield from paired_section(bundle["comparison"])
    for name, stats in bundle["conditions"].items():
        yield f"<h2>{plain(name)}</h2>"
        yield from distribution(stats)
        yield from by_count(stats)
        yield from stages(stats)
        yield from rank_table(stats)
        yield from alarms(stats)
    yield "</body></html>"


def build(study, pair=None, draws=2000, seed=42):
    output = {"conditions": analyze(study)}
    if pair is not None:
        output["comparison"] = compare(study, *pair, draws=draws, seed=seed)
    return output


def render(bundle, fmt):
    if fmt == "json":
        return json.dumps(bundle, indent=2, ensure_ascii=False, allow_nan=False)
    if fmt == "html":
        return "\n".join(document(bundle))
    raise ValueError("Expected json or html")
