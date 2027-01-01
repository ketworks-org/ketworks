"""Energies recorded for a benchmark, read from ketworks.org.

Ketboard changes more often than the package, so the energies are not part of it. The site
writes one file per instance when it is built (nqsbot/energies.py).
"""

from dataclasses import dataclass
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class Energy:
    """One published energy of a benchmark, in the unit and normalization of its page.

    kind is "neural" for a neural quantum state on Ketboard. Energies of other methods are
    "exact", "upper bound" for a variational energy, or "estimate" for anything else, such
    as an extrapolation. text is the value with its error bar, rounded as on the page.
    """

    energy: float
    error: float | None
    kind: str
    method: str
    source: str
    url: str | None
    unit: str
    text: str

    def __str__(self):
        return f"{self.text} {self.unit}, {self.method}, {self.source}"


def read(code):
    """The published file of an instance, from its ID or its key on Ketboard."""
    if code.lower().startswith("kw-"):
        code = code.upper()
    site = os.environ.get("KETWORKS_SITE", "https://ketworks.org").rstrip("/")
    url = f"{site}/energies/{quote(code, safe='')}.json"
    try:
        with urlopen(Request(url, headers={"User-Agent": "ketworks"}), timeout=30) as reply:
            data = json.load(reply)
    except HTTPError as exc:
        if exc.code == 404:
            raise ValueError(f"Ketboard has no benchmark {code!r}") from exc
        raise ConnectionError(f"{site} answered with status {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise ConnectionError(f"Cannot reach {site}. Energies need a connection") from exc
    except ValueError as exc:
        raise ConnectionError(f"{site} sent no valid energies for {code!r}") from exc
    if data.get("schema_version") != 1:
        raise ValueError("Unknown file format. Upgrade with pip install --upgrade ketworks")
    return data


def entries(data):
    """The energies in a published file, lowest first."""
    return [
        Energy(
            energy=float(row["energy"]),
            error=None if row["error"] is None else float(row["error"]),
            unit=data["unit"],
            **{k: row[k] for k in ("kind", "method", "source", "url", "text")},
        )
        for row in data["energies"]
    ]


def energies(benchmark):
    """Current energies of a benchmark on Ketboard and from other methods, lowest first.

    The argument is a problem, an ID such as "KW-0001" or the key of any Ketboard instance,
    including molecules and solids. This needs a connection to ketworks.org.
    """
    code = benchmark if isinstance(benchmark, str) else benchmark.id
    if code is None:
        raise ValueError("This problem is not a benchmark. kw.nearest lists close ones")
    return entries(read(code))
