"""Command line: ketworks energies KW-0001"""

import argparse
import json
import os
import shutil
import sys

from .board import entries, read


def _table(rows):
    """Align the columns. In a terminal, shorten method and source to its width."""
    rows = [("Energy", "Kind", "Method", "Source"), *rows]
    widths = [max(len(row[k]) for row in rows) for k in range(4)]
    if sys.stdout.isatty():
        room = shutil.get_terminal_size().columns - widths[0] - widths[1] - 6
        widths[3] = min(widths[3], max(20, room // 2))
        widths[2] = min(widths[2], max(20, room - widths[3]))
    for row in rows:
        cells = (c if len(c) <= w else c[: w - 1] + "…" for c, w in zip(row, widths))
        print("  ".join(f"{c:<{w}}" for c, w in zip(cells, widths)).rstrip())


def _energies(args):
    data = read(args.benchmark)
    if args.only:
        neural = args.only == "neural"
        data["energies"] = [
            row for row in data["energies"] if (row["kind"] == "neural") == neural
        ]
    if args.json:
        json.dump(data, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return
    name = data["id"] or data["benchmark_id"]
    print(f"{name}  {data['title']}\n{data['unit']}, lowest first\n")
    rows = entries(data)
    if rows:
        _table([(r.text, r.kind, r.method, r.source) for r in rows])
    else:
        print("No energies recorded.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ketworks", description="Benchmarks on ketworks.org")
    commands = parser.add_subparsers(required=True, metavar="command")
    p = commands.add_parser(
        "energies",
        help="energies of neural quantum states and other methods",
        description="Current energies of a benchmark on ketworks.org, lowest first.",
    )
    p.add_argument("benchmark", help="ID such as KW-0001, or the key of a Ketboard instance")
    p.add_argument(
        "--only",
        choices=("neural", "references"),
        help="neural quantum states, or the reference energies of other methods",
    )
    p.add_argument("--json", action="store_true", help="all recorded fields as JSON")
    p.set_defaults(run=_energies)
    args = parser.parse_args(argv)
    try:
        args.run(args)
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader, such as head, has enough. Keep Python from flushing again on exit.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (ConnectionError, ValueError) as exc:
        sys.exit(f"ketworks: {exc}")


if __name__ == "__main__":
    main()
