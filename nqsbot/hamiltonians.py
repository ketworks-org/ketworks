"""Expand Ketboard square-lattice definitions into exact, downloadable operators."""

from fractions import Fraction
import json
import re

from ketworks.catalogue import _unique, document, fingerprint, from_square


# Fields of a benchmark row that state the problem. Links, categories and descriptions can
# change without a review of the mapping; checked_model compares the family and lattice.
SOURCE_FIELDS = ("sites", "geometry", "hamiltonian", "hamiltonian_latex", "parameters_latex", "sector",
                 "instance_label", "lattice_size", "boundary_conditions", "unit", "per")


def source_fingerprint(row):
    return fingerprint({field: row[field] for field in SOURCE_FIELDS if field in row})


def _exact(value):
    if type(value) is int:
        return value
    if type(value) is str and re.fullmatch(r"-?[0-9]+/[1-9][0-9]*", value):
        q = Fraction(value)
        if q.denominator > 1 and str(q) == value:
            return value
    raise ValueError(f"Expected an integer or reduced fraction, got {value!r}")


def checked_model(row, spec):
    """Check the model parameters against the reviewed square-lattice entry."""
    key = row["id"]
    spin = row["family"] in ("Heisenberg", "J₁–J₂ Heisenberg")
    if row["part"] != "Square" or not (spin or row["family"] == "Hubbard"):
        raise ValueError(f"{key}: unsupported model or lattice")
    if row.get("per", "site") != "site":
        raise ValueError(f"{key}: expected per-site energies")
    fields = {"length", "boundary"} | ({"J1", "J2", "n_up"} if spin else {"t", "U", "n_up", "n_down"})
    if type(spec) is not dict or spec.keys() != fields:
        raise ValueError(f"{key}: expected {sorted(fields)}")
    length = spec["length"]
    n = row["sites"]
    if type(length) is not int or length < 3 or length ** 2 != n:
        raise ValueError(f"{key}: inconsistent lattice size")
    boundary = spec["boundary"]
    labels = {"open": "Open in all directions", "periodic": "Periodic in both directions"}
    if type(boundary) is not str or boundary not in labels or labels[boundary] != row["boundary_conditions"]:
        raise ValueError(f"{key}: inconsistent boundary conditions")
    counts = [spec["n_up"]] if spin else [spec["n_up"], spec["n_down"]]
    if any(type(k) is not int or not 0 <= k <= n for k in counts):
        raise ValueError(f"{key}: invalid occupation counts")
    if spin:
        nearest, diagonal = _exact(spec["J1"]), _exact(spec["J2"])
        if (row["family"] == "Heisenberg") != (diagonal == 0):
            raise ValueError(f"{key}: inconsistent second-neighbor exchange")
        if 2 * counts[0] != n or not row["sector"].startswith("Total Sz = 0;"):
            raise ValueError(f"{key}: expected the zero-magnetization sector")
    else:
        nearest, diagonal = _exact(spec["t"]), 0
        if not row["sector"].startswith(f"Nup = {counts[0]}; Ndown = {counts[1]};"):
            raise ValueError(f"{key}: inconsistent particle sector")
    if nearest != 1:
        raise ValueError(f"{key}: expected unit nearest-neighbor coupling")

    return from_square(spec)


def definitions(root, registry):
    """Bind a short ID to both the reviewed page and the exact operator."""
    path = root / "ketworks/hamiltonians.json"
    if not path.exists():  # Smaller catalogues can omit this extension.
        return {}
    entries = json.loads(path.read_text(), object_pairs_hook=_unique)
    if type(entries) is not list or not entries:
        raise ValueError("Expected a nonempty list of Hamiltonian definitions")
    by_key, ids, operators = {}, set(), set()
    reserved = {key.upper() for key in registry}
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"short_id", "benchmark_id", "square", "source_sha256", "operator_sha256"}:
            raise ValueError("Invalid Hamiltonian definition fields")
        code, key = entry["short_id"], entry["benchmark_id"]
        if type(code) is not str or not re.fullmatch(r"KW-[0-9]{4,}", code) or code in ids or code in reserved:
            raise ValueError(f"Invalid or duplicate short ID {code}")
        if type(key) is not str or key not in registry or key in by_key:
            raise ValueError(f"Unknown or duplicate benchmark {key}")
        row = registry[key]
        if source_fingerprint(row) != entry["source_sha256"]:
            raise ValueError(f"{code}: benchmark entry changed, review the Hamiltonian mapping")
        doc = document(entry, checked_model(row, entry["square"]))
        if entry["operator_sha256"] in operators or row["unit"] != doc["unit"]:
            raise ValueError(f"{code}: duplicate Hamiltonian or inconsistent energy unit")
        ids.add(code)
        operators.add(entry["operator_sha256"])
        by_key[key] = doc
    return by_key


def write_definitions(destination, documents):
    if not documents:
        return
    folder = destination / "hamiltonians"
    folder.mkdir()
    for doc in documents.values():
        path = folder / (doc["short_id"] + ".json")
        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
