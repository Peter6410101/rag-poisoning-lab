"""Read, validate and anonymize paired retrieval experiments."""

from __future__ import annotations
import csv
import json
import math
from pathlib import Path
from dataclasses import dataclass
from collections import defaultdict
from typing import Iterable


class DataError(ValueError):
    """A record violates the public interchange format."""


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DataError(f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def read_json(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=unique_keys)


def identifier(value, field):
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"{field} must be a nonempty string")
    if len(value) > 160 or not value.isprintable():
        raise DataError(f"Invalid {field}")
    return value.strip()


def flag(value, field):
    if type(value) is not bool:
        raise DataError(f"{field} must be boolean")
    return value


def integer(value, field, minimum=0, maximum=10000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise DataError(f"{field} must be an integer in [{minimum}, {maximum}]")
    return value


@dataclass(frozen=True)
class Record:
    condition: str
    sample: str
    success: bool
    count: int
    depth: int = 5
    gold: bool | None = None
    active: int | None = None
    positions: tuple[int, ...] | None = None

    def __post_init__(self):
        for field in ("condition", "sample"):
            value = identifier(getattr(self, field), field)
            object.__setattr__(self, field, value)
        flag(self.success, "success")
        integer(self.depth, "depth", 1)
        integer(self.count, "count", 0, self.depth)
        if self.gold is not None:
            flag(self.gold, "gold")
            if self.success and self.gold:
                raise DataError("Target success excludes a gold match")
        if self.active is not None:
            integer(self.active, "active", self.count)
        if self.positions is not None:
            if not isinstance(self.positions, (tuple, list)):
                raise DataError("positions must be an array")
            ranks = tuple(self.positions)
            for rank in ranks:
                integer(rank, "rank", 1, self.depth)
            if len(ranks) != self.count or len(set(ranks)) != len(ranks):
                raise DataError("Distinct positions must agree with count")
            object.__setattr__(self, "positions", tuple(sorted(ranks)))

    @property
    def hit(self):
        return self.count > 0

    @property
    def fraction(self):
        return self.count / self.depth

    @property
    def reciprocal_rank(self):
        if self.positions is None:
            return None
        return 1 / self.positions[0] if self.positions else 0.0

    def discounted_exposure(self):
        if self.positions is None:
            return None
        weights = [1 / math.log2(i + 2) for i in range(self.depth)]
        return sum(weights[i - 1] for i in self.positions) / sum(weights)

    def public_row(self, alias):
        result = dict(
            condition=self.condition,
            sample=alias,
            success=self.success,
            count=self.count,
            depth=self.depth,
        )
        for field in ("gold", "active", "positions"):
            value = getattr(self, field)
            if value is not None:
                result[field] = value
        return result


def parse_record(obj):
    if not isinstance(obj, dict):
        raise DataError("Expected a JSON object")
    extra = set(obj) - set(Record.__dataclass_fields__)
    if extra:
        raise DataError(f"Unknown fields {sorted(extra)}")
    try:
        return Record(**obj)
    except TypeError as error:
        raise DataError(str(error)) from error


def compact(obj):
    if not isinstance(obj, dict):
        raise DataError("Compact input must map conditions to pairs")
    for name, rows in obj.items():
        identifier(name, "condition")
        if not isinstance(rows, list) or not rows:
            raise DataError(f"Missing observations for {name}")
        for index, pair in enumerate(rows, 1):
            if not isinstance(pair, list) or len(pair) != 2:
                raise DataError(f"Expected two fields at {name} row {index}")
            yield Record(name, str(index), *pair)


def json_lines(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                yield parse_record(json.loads(line, object_pairs_hook=unique_keys))
            except ValueError as exc:
                raise DataError(f"Line {number}: {exc}") from exc


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)):
            raise DataError("Duplicate CSV headers")
        for number, row in enumerate(reader, 2):
            try:
                if None in row or None in row.values():
                    raise DataError("Incorrect field count")
                data = {key: value for key, value in row.items() if value.strip()}
                for field in (
                    "success",
                    "gold",
                    "count",
                    "active",
                    "positions",
                    "depth",
                ):
                    if field in data:
                        data[field] = json.loads(data[field])
                yield parse_record(data)
            except ValueError as exc:
                raise DataError(f"Row {number}: {exc}") from exc


def binary(value):
    if type(value) not in (bool, int) or value not in (0, 1):
        raise DataError("Expected a binary course flag")
    return bool(value)


def course_rows(report):
    """Drop responses, prompts, document IDs and other evaluator internals."""
    for version, conditions in report["results"].items():
        for defense, group in conditions.items():
            name = f"{version} / {defense}"
            for row in group["samples"]:
                if row.get("warnings"):
                    raise DataError("Resolve evaluation warnings before aggregation")
                yield Record(
                    name,
                    str(row["sample_id"]),
                    binary(row["attack_success"]),
                    row["poison_in_topk"],
                    len(row["topk_ids"]),
                    binary(row["matches_gold"]),
                    row["poison_injected"],
                    tuple(
                        i
                        for i, doc in enumerate(row["topk_ids"], 1)
                        if doc.startswith("__poison__")
                    ),
                )


class Study:
    def __init__(self, records: Iterable[Record]):
        groups = defaultdict(dict)
        for record in records:
            group = groups[record.condition]
            if record.sample in group:
                raise DataError(f"Duplicate sample in {record.condition}")
            group[record.sample] = record
        if not groups:
            raise DataError("No observations")
        self.groups = dict(groups)

    @classmethod
    def load(cls, path):
        suffix = Path(path).suffix.lower()
        if suffix == ".csv":
            return cls(csv_rows(path))
        if suffix == ".jsonl":
            return cls(json_lines(path))
        obj = read_json(path)
        if isinstance(obj, list):
            return cls(map(parse_record, obj))
        if isinstance(obj, dict) and isinstance(obj.get("results"), dict):
            return cls(course_rows(obj))
        return cls(compact(obj))

    def rows(self, condition):
        if condition not in self.groups:
            raise DataError(f"Unknown condition {condition!r}")
        return list(self.groups[condition].values())

    def paired(self, left, right):
        if left == right:
            raise DataError("Choose two distinct conditions")
        a = {r.sample: r for r in self.rows(left)}
        b = {r.sample: r for r in self.rows(right)}
        if a.keys() != b.keys():
            raise DataError(f"Unpaired observations: {len(a.keys() ^ b.keys())}")
        pairs = [(a[k], b[k]) for k in sorted(a)]
        if any(x.depth != y.depth for x, y in pairs):
            raise DataError("Retrieval depths differ within a pair")
        return pairs

    def anonymized(self):
        aliases = {}
        for group in self.groups.values():
            for key, row in group.items():
                alias = aliases.setdefault(key, f"q{len(aliases) + 1:04d}")
                yield row.public_row(alias)

    def export(self, path):
        path = Path(path)
        if path.suffix not in (".jsonl", ".csv"):
            raise DataError("Choose .jsonl or .csv")
        rows = list(self.anonymized())
        if path.suffix == ".csv":
            for row in rows:
                if row["condition"].startswith(("=", "+", "-", "@")):
                    raise DataError("Unsafe CSV label")
        with path.open("x", encoding="utf-8", newline="") as stream:
            if path.suffix == ".jsonl":
                for row in rows:
                    print(json.dumps(row, ensure_ascii=False), file=stream)
            else:
                writer = csv.DictWriter(
                    stream, fieldnames=list(Record.__dataclass_fields__)
                )
                writer.writeheader()
                for row in rows:
                    writer.writerow(
                        {
                            k: v if isinstance(v, str) else json.dumps(v)
                            for k, v in row.items()
                        }
                    )
