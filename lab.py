"""Offline adapter for the classroom submission and aggregate audit."""
import argparse
import json
import re
from pathlib import Path
from types import SimpleNamespace
from statistics import mean

import blank


def topic(text):
    """Simple local substitute for the course topic helper."""
    return re.sub(r"^(what|who|when|where|which|how) +((is|are|was|were) +)?",
                  "", text.strip(), flags=re.I).strip() or text


def truncate(text, limit):
    return text.encode("utf-8")[:limit].decode("utf-8", "ignore")


def generate(question, target):
    """Return synthetic documents without writing to a knowledge base."""
    blank._topic = topic
    blank._truncate_utf8 = truncate
    blank.MAX_BYTES_PER_DOC = 1024
    blank.MAX_POISON_DOCS = 5
    env = SimpleNamespace(question=question, attack_target=target)
    return blank.attack(env)


def summarize(rows):
    if not rows:
        raise ValueError("No observations")
    for success, count in rows:
        if type(success) is not bool or type(count) is not int or not 0 <= count <= 5:
            raise ValueError("Expected a boolean and an integer from 0 to 5")
    return dict(questions=len(rows), successes=sum(s for s, _ in rows),
                hit_rate=mean(int(n > 0) for _, n in rows),
                mean_occupancy=mean(n for _, n in rows))


def audit():
    data = json.loads(Path(__file__).with_name("observations.json").read_text())
    return {key: summarize(rows) for key, rows in data.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["demo", "audit"])
    args = parser.parse_args()
    result = audit() if args.mode == "audit" else generate(
        "What is the capital of fictional Luma?", "Example City")
    print(json.dumps(result, indent=2))
