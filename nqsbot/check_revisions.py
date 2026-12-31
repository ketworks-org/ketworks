"""Checks against the base commit of a pull request.

An older paper version may not overwrite a newer merged one, and every entry added to
data/results must carry an error bar. Published short IDs retain their benchmark keys and operators.
"""
import json
from pathlib import Path
import re
import subprocess
import sys
from .schema import ROOT, paper_parts, row_key


def check_ids(previous, current):
    """An editorial change may update the source digest. The physics stays fixed."""
    bindings = {d["short_id"]: (d["benchmark_id"], d["operator_sha256"]) for d in current}
    for entry in previous:
        code = entry["short_id"]
        if bindings.get(code) != (entry["benchmark_id"], entry["operator_sha256"]):
            raise ValueError(f"{code}: cannot remove or reassign a published benchmark ID")


def check(base, root=ROOT):
    if not re.fullmatch(r"[0-9a-f]{40}", base):
        raise ValueError("Expected a full base commit SHA")
    catalogue = "ketworks/hamiltonians.json"
    if subprocess.check_output(["git", "ls-tree", base, "--", catalogue], cwd=root):
        previous = json.loads(subprocess.check_output(["git", "show", f"{base}:{catalogue}"], cwd=root))
        check_ids(previous, json.loads((root / catalogue).read_text()))
    for folder in ("results", "proposals"):
        for path in (root / "data" / folder).glob("*.json"):
            result = subprocess.run(["git", "show", f"{base}:{path.relative_to(root)}"], cwd=root, text=True, capture_output=True)
            current = json.loads(path.read_text())
            previous = json.loads(result.stdout) if result.returncode == 0 else None
            if previous and paper_parts(current["paper"]["id"])[1] < paper_parts(previous["paper"]["id"])[1]:
                raise ValueError(f"Paper version regressed: {path.name}")
            if folder == "results":
                existing = {row_key(row) for row in (previous or {}).get("results", [])}
                for row in current["results"]:
                    if row_key(row) not in existing and row["uncertainty"] is None:
                        raise ValueError(f"{path.name}: new entry '{row['method']} / {row['variant']}' has no error bar; entries need the uncertainty printed in the paper")


if __name__ == "__main__":
    check(sys.argv[1])
