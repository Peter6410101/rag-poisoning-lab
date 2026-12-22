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
