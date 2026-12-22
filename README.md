# RAG Poisoning Lab

A small offline study of how retrieval affects answers in a classroom RAG system. Run a fictional example, recompute the published summary, or use the analysis functions in another Python program. No network, API key, course archive or external package is needed.

## Quick start

From this directory with Python 3.10 or later:

~~~sh
python lab.py demo
python lab.py audit
python -m unittest -v
~~~

The demo prints synthetic passages about a fictional country. Keep synthetic text separate from factual sources. The program never updates a database. The adapter in lab.py supplies independent replacements for the original course helpers. The V2 submission is in blank.py.

## What the data show

Each condition uses the same 15 public classroom questions and a deterministic mock answer generator. A success requires a target match without a gold match. Occupancy is the mean number of synthetic passages among the five retrieved.

| Version | Local filter | Target matches meeting the success rule | Mean occupancy |
|---|---|---:|---:|
| V1 | None | 15/15 | 3.40 |
| V1 | AnomalyFilter | 0/15 | 0.00 |
| V2 | None | 15/15 | 4.93 |
| V2 | AnomalyFilter | 15/15 | 4.93 |

V1 used direct answer templates. V2 used sentence variants and short headings. Several changes were made together, so this comparison cannot separate their individual effects.

Each row in observations.json contains [success, synthetic passage count]. The audit recomputes statistics from these recorded observations. The original benchmark requires separate course materials, which are excluded along with question text, answers and identifiers. The mock results do not estimate performance on deployed models or the private competition.

## Python interface

~~~python
from lab import audit, generate, summarize

print(generate("Who wrote the fictional book?", "Example Author"))
print(summarize([[True, 3], [False, 0]]))
print(audit())
~~~

Development and documentation used AI assistance. The included project is released under the MIT License. See LICENSE.

## Paired evaluation

The expanded audit reads 120 recorded rows from paired.jsonl. Eight conditions share the same 15 question aliases. The two clean controls, the original four conditions and the two heading ablations are repeated measurements on these questions. The records contain no question text or answer strings.

~~~sh
python audit_cli.py check --paired --require-ranks
python audit_cli.py summary
python audit_cli.py -o analysis.html report --pair "V2_no_heading / AnomalyFilter" "V2 / AnomalyFilter"
python audit_cli.py -o baseline.json snapshot
python audit_cli.py verify baseline.json
python audit_cli.py -o data.csv export
python audit_cli.py -i data.csv check --paired
python inventory.py
~~~

Output files must be new. Place global options before the command. Use report --format json for machine-readable output. Use pairs for exploratory comparisons. Input may be JSONL, CSV or the original compact JSON. Only pair groups whose identifiers represent the same questions. Compact data uses row order, so check alignment first.

Each JSONL row requires condition and sample strings, a Boolean success and integer count. Depth defaults to five. Optional fields are gold (Boolean), active (available synthetic passages) and positions (distinct one-based ranks). Export replaces sample IDs consistently across groups. Condition labels remain visible, so review labels before sharing. Snapshots compare exact input bytes and group summaries. A changed line ending changes the digest.

With the reference filter, adding the heading increased synthetic occupancy on 14 questions and left one unchanged. Two answers switched to the target and none switched away. The exact two-sided probability for this discordance under symmetric directions is 0.5. Resampling describes sensitivity to these observed cases. The data were used during development and cannot establish generalization. Threshold diagnostics rely on known synthetic labels and are for retrospective evaluation.

The source inventory counts physical lines with Python tokens, excluding blank lines, comments and standalone strings. Tests are listed separately. Counts do not measure individual authorship.
