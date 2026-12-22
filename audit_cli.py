"""Command-line interface for repeatable offline retrieval audits."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from itertools import combinations
from records import Study, DataError, read_json
from analysis_tools import compare, summarize
from reporting import build, render

DEFAULT = Path(__file__).with_name("paired.jsonl")


def digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            hasher.update(block)
    return hasher.hexdigest()


def inventory(study):
    all_ids = set()
    common = None
    groups = {}
    for name, group in study.groups.items():
        ids = set(group)
        all_ids.update(ids)
        common = ids if common is None else common & ids
        rows = list(group.values())
        groups[name] = dict(
            rows=len(rows),
            depths=sorted({r.depth for r in rows}),
            with_ranks=sum(r.positions is not None for r in rows),
            with_gold=sum(r.gold is not None for r in rows),
            with_active=sum(r.active is not None for r in rows),
        )
    return dict(
        distinct_questions=len(all_ids),
        common_questions=len(common),
        complete=common == all_ids,
        conditions=groups,
    )


def check(study, args):
    info = inventory(study)
    if args.paired:
        names = list(study.groups)
        if len(names) < 2:
            raise DataError("Pairing requires multiple conditions")
        for name in names[1:]:
            study.paired(names[0], name)
    if args.require_ranks:
        for name, data in info["conditions"].items():
            if data["with_ranks"] != data["rows"]:
                raise DataError(f"Missing positions for {name}")
    info["sha256"] = digest(args.input)
    return info


def compare_all(study, args):
    if len(study.groups) < 2:
        raise DataError("Need two or more groups")
    if len(study.groups) > 20:
        raise DataError("Select at most 20 groups for all-pairs analysis")
    records = []
    for first, second in combinations(study.groups, 2):
        stats = compare(study, first, second, args.draws, args.seed)
        records.append(stats)
    return records


def summary(study):
    for name in study.groups:
        info = summarize(study.rows(name))
        yield dict(
            condition=name,
            questions=info["n"],
            successes=info["target"]["hits"],
            exposures=info["retrieval"]["hits"],
            mean_count=info["occupancy"]["mean"],
        )


def snapshot(study, args):
    return dict(schema=1, sha256=digest(args.input), summary=list(summary(study)))


def verify(study, args):
    saved = read_json(args.baseline)
    if not isinstance(saved, dict) or saved.get("schema") != 1:
        raise DataError("Unsupported baseline format")
    fresh = snapshot(study, args)
    if saved.get("summary") != fresh["summary"]:
        raise DataError("Summary drift detected")
    if saved.get("sha256") != fresh["sha256"]:
        raise DataError("Input bytes changed although aggregate results match")
    return dict(verified=True, sha256=fresh["sha256"])


def write_result(data, path):
    if path is None:
        print(data)
        return
    with path.open("x", encoding="utf-8") as output:
        print(data, file=output)


def subset(study, names):
    if not names:
        return study
    if len(set(names)) != len(names):
        raise DataError("Repeated condition selector")
    return Study(r for name in names for r in study.rows(name))


def positive_draws(raw):
    n = int(raw)
    if n < 100 or n > 100000:
        raise argparse.ArgumentTypeError("Draws must be between 100 and 100000")
    return n


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "-i",
        "--input",
        type=Path,
        default=DEFAULT,
        help="Input file (default: paired.jsonl)",
    )
    cli.add_argument("-o", "--output", type=Path, help="Create a new output file")
    cli.add_argument(
        "--condition", action="append", help="Include a named group, repeat for more"
    )
    commands = cli.add_subparsers(dest="action", required=True)
    validate = commands.add_parser(
        "check", help="Inventory input and validate the design"
    )
    validate.add_argument(
        "--paired", action="store_true", help="Require matching IDs and depths"
    )
    validate.add_argument("--require-ranks", action="store_true")
    commands.add_parser("summary", help="Print compact group metrics")
    commands.add_parser(
        "export", help="Replace sample identifiers and write CSV or JSONL"
    )
    commands.add_parser("snapshot", help="Record input checksum and summary")
    verify_cmd = commands.add_parser(
        "verify", help="Compare data with a saved snapshot"
    )
    verify_cmd.add_argument("baseline", type=Path)
    report = commands.add_parser(
        "report", help="Generate aggregate JSON or standalone HTML"
    )
    report.add_argument("--format", choices=["json", "html"], default="html")
    report.add_argument("--pair", nargs=2, metavar=("LEFT", "RIGHT"))
    pairs = commands.add_parser(
        "pairs", help="Compare every pair of selected conditions"
    )
    for command in [pairs, report]:
        command.add_argument("--draws", type=positive_draws, default=2000)
        command.add_argument("--seed", type=int, default=42)
    return cli


def execute(args):
    study = subset(Study.load(args.input), args.condition)
    if args.action == "export":
        if args.output is None:
            raise DataError("Export requires -o with .csv or .jsonl")
        study.export(args.output)
        return
    if args.action == "report":
        bundle = build(study, args.pair, args.draws, args.seed)
        bundle["input_sha256"] = digest(args.input)
        write_result(render(bundle, args.format), args.output)
        return
    if args.action == "summary":
        result = list(summary(study))
    elif args.action == "pairs":
        result = compare_all(study, args)
    elif args.action == "snapshot":
        result = snapshot(study, args)
    elif args.action == "verify":
        result = verify(study, args)
    else:
        result = check(study, args)
    write_result(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False), args.output
    )


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        execute(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Audit failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
