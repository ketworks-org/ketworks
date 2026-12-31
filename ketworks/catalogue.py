"""Read the same compact catalogue in the website build and in an installed wheel."""

from functools import cache
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path

from .models import MODELS


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("ascii")).hexdigest()


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key in Hamiltonian catalogue")
    return obj


def from_description(data):
    """Build the problem stored in a catalogue entry."""
    if type(data) is not dict or data.get("model") not in MODELS:
        raise ValueError("Unknown model in Hamiltonian catalogue")
    arguments = {k: v for k, v in data.items() if k != "model"}
    try:
        problem = MODELS[data["model"]](**arguments)
    except TypeError as exc:
        raise ValueError(f"Invalid arguments for {data['model']}") from exc
    # Exactly one spelling per problem: no floats, booleans for numbers or missing fields.
    if fingerprint(problem.describe()) != fingerprint(data):
        raise ValueError("Problem is not in its canonical form")
    return problem


def document(entry, problem):
    operator = problem.spec()
    if fingerprint(operator) != entry["operator_sha256"]:
        raise ValueError(f"{entry['short_id']}: changed Hamiltonian")
    return {
        **entry,
        "schema_version": 1,
        "operator": operator,
        "unit": problem.unit,
        "energy_per": "site",
        "constant_shift": 0,
        "site_order": problem._cluster.order(),
        "convention": problem.convention,
    }


@cache
def _catalogue():
    entries = json.loads(
        files("ketworks").joinpath("hamiltonians.json").read_text(encoding="utf8"),
        object_pairs_hook=_unique,
    )
    by_id, by_model = {}, {}
    for entry in entries:
        code = entry["short_id"]
        model = from_description(entry["problem"])
        if code in by_id or model in by_model:
            raise ValueError("Ambiguous benchmark mapping")
        by_id[code] = (model, entry)
        by_model[model] = code
    return by_id, by_model


def benchmark(code):
    """Look up a Ketboard short ID offline."""
    if type(code) is not str or code.upper() not in _catalogue()[0]:
        raise ValueError(f"Unknown benchmark ID {code!r}")
    model, entry = _catalogue()[0][code.upper()]
    document(entry, model)
    return model


def load(path):
    """Load a downloaded Hamiltonian only if it matches the packaged definition."""
    data = json.loads(Path(path).read_text(encoding="utf8"), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError("Expected a Ketboard Hamiltonian document")
    model = benchmark(data.get("short_id"))
    expected = document(_catalogue()[0][model.id][1], model)
    # The source digest follows the wording of the site, which can change between
    # a release of this package and a download. Everything else has to agree.
    data.pop("source_sha256", None)
    del expected["source_sha256"]
    if fingerprint(data) != fingerprint(expected):
        raise ValueError("Download differs from the packaged definition")
    return model


def identify(operator):
    """Identify an exact operator dictionary or an existing NetKet operator."""
    by_id, by_model = _catalogue()
    if isinstance(operator, dict):
        digest = fingerprint(operator)
        found = [p for p, entry in by_id.values() if entry["operator_sha256"] == digest]
    else:
        from .compare import expand, same

        a = expand(operator)
        found = [p for p in by_model if p._space() == a.space and same(a, expand(p))]
    if len(found) != 1:
        raise ValueError(
            "No unique exact Ketboard match. kw.recognize allows other conventions"
        )
    return benchmark(found[0].id)
