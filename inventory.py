"""Count physical source lines using tokens, excluding standalone string literals."""

import ast
import tokenize
from pathlib import Path


def measure(path):
    with tokenize.open(path) as handle:
        source = handle.read()
    tree = ast.parse(source, filename=str(path))
    skipped = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            if isinstance(node.value.value, str):
                skipped.update(range(node.lineno, node.end_lineno + 1))
    ignored = {
        tokenize.ENCODING,
        tokenize.COMMENT,
        tokenize.NEWLINE,
        tokenize.NL,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
    lines = set()
    with path.open("rb") as handle:
        for token in tokenize.tokenize(handle.readline):
            if token.type not in ignored:
                lines.update(range(token.start[0], token.end[0] + 1))
    physical = source.splitlines()
    code = sum(bool(physical[i - 1].strip()) for i in lines - skipped)
    return len(physical), code


def inventory(directory):
    for path in sorted(directory.glob("*.py")):
        category = "test" if path.name.startswith("test_") else "production"
        yield category, path.name, *measure(path)


def main():
    rows = list(inventory(Path(__file__).parent))
    print(f"{'File':25} {'Physical':>10} {'Code':>10}")
    for group in ("production", "test"):
        physical_total = code_total = 0
        for kind, name, physical, code in rows:
            if kind != group:
                continue
            physical_total += physical
            code_total += code
            print(f"{name:25} {physical:10} {code:10}")
        print(f"{group.upper():25} {physical_total:10} {code_total:10}")


if __name__ == "__main__":
    main()
