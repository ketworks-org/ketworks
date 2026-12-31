"""Compare Hamiltonians by their terms, however they were written.

Spin operators are expanded in Pauli strings. Fermion operators are expanded in products
of 1, Z = 1 - 2n, c and c† on each mode. Both sets are orthogonal under the trace, so the
Hilbert-Schmidt distance of two operators follows from the coefficients alone. No basis
state is enumerated.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import product
import math
from typing import NamedTuple

from .models import _Problem

# Relative tolerances for discovery only. Strict checks compare coefficients directly.
DOUBLE, SINGLE = 1e-9, 1e-6

# Products of ladder operators on one mode, as 2 x 2 matrices in the basis (empty, occupied).
_LADDER = {0: (0, 1, 0, 0), 1: (0, 0, 1, 0)}


@dataclass
class Expansion:
    """Coefficients of an operator in an orthogonal basis.

    space is ("spin", sites, up spins), ("fermion", modes per species, counts) or
    ("boson", sites, particles). A count is None where the number is not conserved. A key of terms is a
    tuple of (mode, symbol) in ascending order of the modes. Up modes precede down modes.
    """

    space: tuple
    terms: dict = field(default_factory=lambda: defaultdict(complex))
    accuracy: float = DOUBLE

    def add(self, key, value):
        self.terms[key] += value

    def add_word(self, word, value):
        """Add a product of ladder operators, given as (mode, dagger) from left to right."""
        order = sorted(range(len(word)), key=lambda k: word[k][0])
        value *= _parity(order)
        by_mode = defaultdict(lambda: (1, 0, 0, 1))
        for k in order:
            mode, dagger = word[k]
            (a, b, c, d), (e, f, g, h) = by_mode[mode], _LADDER[int(dagger)]
            by_mode[mode] = (a * e + b * g, a * f + b * h, c * e + d * g, c * f + d * h)
        factors = []
        for mode, (a, b, c, d) in by_mode.items():
            parts = [(None, (a + d) / 2), ("Z", (a - d) / 2), ("-", b), ("+", c)]
            factors.append([(mode, s, x) for s, x in parts if x])
        for choice in product(*factors):
            key = tuple((m, s) for m, s, _ in choice if s)
            self.add(key, value * math.prod(x for *_, x in choice))

    def reduced(self):
        """Replace the conserved total of Z by its value in the sector.

        A chemical potential or a field along z is then a constant, as it is for every
        state of the sector.
        """
        kind, n, counts = self.space
        terms = defaultdict(complex, self.terms)
        if kind != "boson" and counts is not None:
            for species, count in enumerate(counts):
                if count is None:
                    continue
                keys = [((m, "Z"),) for m in range(species * n, (species + 1) * n)]
                mean = sum(terms.get(k, 0) for k in keys) / n
                if mean:
                    for k in keys:
                        terms[k] -= mean
                    # Z is +1 for an up spin and for an empty mode.
                    total = 2 * count - n if kind == "spin" else n - 2 * count
                    terms[()] += mean * total
        return Expansion(self.space, terms, self.accuracy)

    def norm(self, constant=True):
        return math.sqrt(
            sum(
                abs(v) ** 2 / 2 ** sum(s in "+-" for _, s in k)
                for k, v in self.terms.items()
                if constant or k
            )
        )

    def overlap(self, other):
        """Trace inner product, without the constants."""
        return sum(
            (v * complex(other.terms.get(k, 0)).conjugate()).real
            / 2 ** sum(s in "+-" for _, s in k)
            for k, v in self.terms.items()
            if k
        )

    def minus(self, other, scale=1):
        terms = defaultdict(complex, self.terms)
        for k, v in other.terms.items():
            terms[k] -= scale * v
        return Expansion(self.space, terms, max(self.accuracy, other.accuracy))


def _parity(order):
    """Sign of a permutation."""
    order, sign = list(order), 1
    for i in range(len(order)):
        while order[i] != i:
            j = order[i]
            order[i], order[j] = order[j], order[i]
            sign = -sign
    return sign


_FIELDS = {
    "spin": {"counts"},
    "ising": {"h"},
    "hubbard": {"counts", "U"},
    "spinless": {"counts", "V"},
    "boson": {"counts", "U"},
}


def _expand_spec(spec, cast=float):
    try:
        kind, n = spec["kind"], spec["sites"]
        if spec.keys() != {"kind", "sites", "bonds"} | _FIELDS[kind]:
            raise ValueError("Unexpected or missing operator fields")
        if type(n) is not int or n < 1:
            raise ValueError("Expected a positive number of sites")
        counts = spec.get("counts")
        if kind != "ising" and (
            len(counts) != (2 if kind == "hubbard" else 1)
            or any(
                type(c) is not int or c < 0 or (kind != "boson" and c > n)
                for c in counts
            )
        ):
            raise ValueError("Invalid particle counts")
        bonds = []
        for i, j, w in spec["bonds"]:
            if type(i) is not int or type(j) is not int or not 0 <= i < j < n:
                raise ValueError("Expected ordered, distinct bond endpoints in range")
            bonds.append((i, j, cast(Fraction(w))))
        value = {k: cast(Fraction(spec[k])) for k in ("U", "V", "h") if k in spec}
        if kind == "spin":
            out = Expansion(("spin", n, tuple(counts)))
            for i, j, w in bonds:
                for p in "XYZ":
                    out.add(((i, p), (j, p)), w / 4)
        elif kind == "ising":
            out = Expansion(("spin", n, None))
            for i, j, w in bonds:
                out.add(((i, "Z"), (j, "Z")), -w)
            for i in range(n):
                out.add(((i, "X"),), -value["h"])
        elif kind in ("hubbard", "spinless"):
            out = Expansion(("fermion", n, tuple(counts)))
            for i, j, w in bonds:
                for s in range(len(counts)):
                    a, b = i + s * n, j + s * n
                    out.add_word(((a, 1), (b, 0)), -w)
                    out.add_word(((b, 1), (a, 0)), -w)
            pairs = (
                [(i, i + n, value["U"]) for i in range(n)]
                if kind == "hubbard"
                else [(i, j, value["V"]) for i, j, _ in bonds]
            )
            for a, b, w in pairs:
                out.add_word(((a, 1), (a, 0), (b, 1), (b, 0)), w)
        elif kind == "boson":
            out = Expansion(("boson", n, tuple(counts)))
            for i, j, w in bonds:
                add_boson_hop(out, i, j, -w)
            for i in range(n):
                out.add(((i, "n(n-1)"),), value["U"] / 2)
        else:
            raise ValueError(f"Unknown kind {kind!r}")
    except (KeyError, TypeError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError("Expected an operator dictionary") from exc
    return out


def add_boson_hop(out, i, j, value):
    out.add(((i, "+"), (j, "-")), value)
    out.add(((i, "-"), (j, "+")), value)


def expand(operator):
    """Expand a problem, an operator dictionary or a supported NetKet operator."""
    if isinstance(operator, _Problem):
        operator = operator.spec()
    if isinstance(operator, dict):
        return _expand_spec(operator).reduced()
    from ._netket import expand as expand_netket

    return expand_netket(operator).reduced()


def distance(a, b):
    """Hilbert-Schmidt distance of two Hamiltonians, in their energy unit.

    This is sqrt(Tr |A - B|² / D) over the D states without particle-number constraint.
    It vanishes when the operators agree on the sector, whatever classes, order of terms or
    normal ordering were used to write them. Terms that are constant in the sector count
    through their value. For bosons, whose trace diverges, it is the norm of the difference
    of the coefficients.

    Site numbering, sign rules, constants and units matter: see `identify`.
    """
    a, b = expand(a), expand(b)
    if a.space != b.space:
        raise ValueError(
            f"Different Hilbert spaces or sectors: {a.space} and {b.space}"
        )
    return a.minus(b).norm()


def _reference(problem, accuracy):
    # Round the model couplings once, before expanding products and reducing
    # conserved fields. A global norm tolerance can hide a changed local term.
    if accuracy == SINGLE:
        from numpy import float32

        return _expand_spec(problem.spec(), lambda x: float(float32(x))).reduced()
    return expand(problem)


def same(a, b):
    """Equality of the represented coefficients, including the constant."""
    return a.space == b.space and not any(a.minus(b).terms.values())


def _start(operator, problems):
    """Expand an operator and select the problems on its Hilbert space and sector."""
    if problems is None:
        from .catalogue import _catalogue

        problems = _catalogue()[1]
    a = expand(operator)
    size = a.norm(constant=False)
    if not math.isfinite(size) or not math.isfinite(abs(a.terms.get((), 0))):
        raise ValueError("Nonfinite operator coefficients")
    if not size:
        raise ValueError("The operator is a constant")
    return a, size, [p for p in problems if p._space() == a.space]


class Neighbor(NamedTuple):
    """A benchmark, its relative distance from an operator and the ratio of their units."""

    problem: _Problem
    distance: float
    scale: float


def nearest(operator, n=3, problems=None):
    """The n closest benchmarks on the same Hilbert space and sector, closest first.

    Constants and the unit of energy do not change the physics, so they do not count. The
    distance is the smallest norm of operator - scale * problem - shift over scale >= 0 and
    shift, divided by the norm of the operator without its constant. It lies between 0 and
    1, and 0.05 means couplings that differ by about 5 %.

    Site numbering and sign rules still matter. Candidates are the catalogue or the given
    problems. `identify` finds exact matches in any convention.
    """
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("Expected a positive number of benchmarks")
    a, size, candidates = _start(operator, problems)
    if not candidates:
        raise ValueError(f"No benchmark has this Hilbert space and sector: {a.space}")
    found = []
    for problem in candidates:
        b = expand(problem)
        scale = max(0.0, a.overlap(b) / b.overlap(b))
        rest = a.minus(b, scale).norm(constant=False)
        found.append(Neighbor(problem, rest / size, scale))
    return sorted(found, key=lambda x: x.distance)[:n]


@dataclass(frozen=True)
class Match:
    """operator ≈ scale * problem + shift, after relabeling and signs.

    Site i of the operator is site sites[i] of the problem. signs[m] = -1 where the basis
    differs by a sign: a rotation by π about z for a spin, c → -c for a fermion mode. Modes
    are numbered as in the operator dictionary, up before down. Only a strict
    comparison in the original convention sets exact=True.
    """

    problem: _Problem
    scale: float
    shift: float
    sites: tuple
    signs: tuple
    exact: bool = False

    @property
    def id(self):
        """Short ID of the benchmark."""
        return self.problem.id

    def energy(self, value):
        """Convert a total energy of the operator to the total energy of the problem."""
        return (value - self.shift) / self.scale

    def energy_per_site(self, value):
        """Convert a total energy of the operator to the energy per site on Ketboard.

        Divide an error bar by scale * problem.sites instead. The shift does not affect it.
        """
        return self.energy(value) / self.problem.sites


def _flips(kind, symbol):
    return symbol in ("XY" if kind == "spin" else "+-")


def _relabel(a, sites):
    """Move site i to sites[i], with the sign of reordering fermions."""
    kind, n, _ = a.space
    out = Expansion(a.space, accuracy=a.accuracy)
    for key, value in a.terms.items():
        moved = [(sites[m % n] + m // n * n, s) for m, s in key]
        if kind == "fermion":
            odd = [m for m, s in moved if s in "+-"]
            rank = {m: r for r, m in enumerate(sorted(odd))}
            value = value * _parity([rank[m] for m in odd])
        out.add(tuple(sorted(moved)), value)
    return out


def _gauge(a, b):
    """Signs on the modes that bring a as close to b as a spanning tree allows."""
    kind, n, counts = a.space
    modes = n * (len(counts) if kind == "fermion" else 1)
    if kind == "boson":
        kind = "fermion"
    links = defaultdict(list)
    for key, value in a.terms.items():
        ends = [m for m, s in key if _flips(kind, s)]
        target = b.terms.get(key, 0)
        ratio = (value * complex(target).conjugate()).real
        if ratio and len(ends) in (1, 2):
            # A term on a single mode fixes its sign relative to an extra node.
            i, j = ends if len(ends) == 2 else (ends[0], modes)
            links[i].append((j, 1 if ratio > 0 else -1))
            links[j].append((i, 1 if ratio > 0 else -1))
    signs = [0] * (modes + 1)
    for root in [modes, *range(modes)]:
        if signs[root]:
            continue
        signs[root] = 1
        stack = [root]
        while stack:
            i = stack.pop()
            for j, s in links[i]:
                if not signs[j]:
                    signs[j] = signs[i] * s
                    stack.append(j)
    out = Expansion(a.space, accuracy=a.accuracy)
    for key, value in a.terms.items():
        out.add(key, value * math.prod(signs[m] for m, s in key if _flips(kind, s)))
    return out, tuple(signs[:modes])


def _coupling_graph(a, scale):
    """Sites and pairs of sites, each labeled by the size of its couplings."""
    n = a.space[1]
    labels = defaultdict(list)
    for key, value in a.terms.items():
        size = abs(value) / scale
        if not key or size < 10 * a.accuracy:
            continue
        support = sorted({m % n for m, _ in key})
        if len(support) > 2:
            return None
        text = tuple((support.index(m % n), m // n, s) for m, s in key)
        labels[tuple(support)].append((text, round(size, 5)))
    out = {}
    for support, terms in labels.items():
        swapped = [(tuple(sorted((1 - p, f, s) for p, f, s in t)), v) for t, v in terms]
        plain = [(tuple(sorted(t)), v) for t, v in terms]
        out[support] = repr(
            min(sorted(plain), sorted(swapped)) if len(support) == 2 else sorted(plain)
        )
    return out


def _relabelings(a, b, scale):
    """Candidate site maps from a to b: the identity, then graph isomorphisms."""
    n = a.space[1]
    yield tuple(range(n))
    first, second = _coupling_graph(a, scale), _coupling_graph(b, 1)
    if first is None or second is None:
        return
    if sorted(first.values()) != sorted(second.values()):
        return
    try:
        import igraph
    except ImportError as exc:
        raise ImportError(
            "Matching site numberings needs igraph (part of NetKet)"
        ) from exc
    palette = {t: k + 1 for k, t in enumerate(sorted(set(first.values())))}

    def build(graph):
        # Bliss colors vertices only, so each coupling becomes a vertex between its sites.
        pairs = [s for s in graph if len(s) == 2]
        colors = [palette.get(graph.get((i,)), 0) for i in range(n)]
        colors += [len(palette) + palette[graph[p]] for p in pairs]
        edges = [(i, n + k) for k, p in enumerate(pairs) for i in p]
        return igraph.Graph(n=n + len(pairs), edges=edges), colors

    (g, cg), (h, ch) = build(first), build(second)
    if g.vcount() != h.vcount():
        return
    found, *maps = g.isomorphic_bliss(
        h, color1=cg, color2=ch, return_mapping_12=True, return_mapping_21=True
    )
    if not found:
        return
    # Releases of igraph disagree on which map is which. Keep the one that carries edges.
    edges = {frozenset(e) for e in h.get_edgelist()}
    maps = [
        p
        for p in maps
        if all(frozenset((p[i], p[j])) in edges for i, j in g.get_edgelist())
    ]
    if not maps:
        return
    sites = maps[0][:n]
    # Sizes of couplings do not show signs, such as the direction of an antiperiodic
    # boundary. Follow the map by symmetries of the target, up to a fixed number.
    generators = h.automorphism_group(color=ch)
    queue, seen = [tuple(sites)], {tuple(sites)}
    for sites in queue:
        yield sites
        for generator in generators:
            image = tuple(generator[s] for s in sites)
            if image not in seen and len(seen) < 64:
                seen.add(image)
                queue.append(image)


def identify(operator, problems=None):
    """Search for a benchmark allowing changes of convention and numerical error.

    The operator can be a NetKet operator, an operator dictionary or a problem. It may differ
    from the benchmark by a constant, a positive overall factor, the numbering of the sites
    and signs of the basis states, such as Marshall's rule. The result states how, and
    converts a total energy E to that of the page: `identify(H).energy_per_site(E)`.
    Candidates are the catalogue or the given problems. Strict matches take precedence. Only those
    have match.exact set, even if a numerical match needs no change of convention.

    A negative factor, a particle-hole transformation or an exchange of up and down spins
    in a polarized sector is not tried, so a failure does not prove that two models differ.
    Use `problem.check_hamiltonian` to require the convention of the benchmark.
    """
    a, size, candidates = _start(operator, problems)
    # All catalogue coefficients are real in this basis. Relabeling, signs,
    # a positive scale and a real energy shift preserve that property.
    if any(v.imag for v in a.terms.values()):
        raise ValueError("Complex coefficients cannot match a real benchmark")
    kind, n, counts = a.space
    modes = n * (len(counts) if kind == "fermion" else 1)
    # A rational difference can disappear completely on conversion to float.
    # Compare the original dictionaries before considering numerical matches.
    from .catalogue import fingerprint

    spec = operator.spec() if isinstance(operator, _Problem) else operator
    digest = fingerprint(spec) if isinstance(spec, dict) else None
    for problem in candidates:
        strict = (
            fingerprint(problem.spec()) == digest
            if digest is not None
            else same(a, _reference(problem, a.accuracy))
        )
        if strict:
            return Match(problem, 1.0, 0.0, tuple(range(n)), (1,) * modes, exact=True)
    for problem in candidates:
        b = expand(problem)
        scale = size / b.norm(constant=False)
        limit = max(a.accuracy, b.accuracy) * size
        for sites in _relabelings(a, b, scale):
            moved, signs = _gauge(_relabel(a, sites), b)
            difference = moved.minus(b, scale)
            if difference.norm(constant=False) <= limit:
                shift = difference.terms.get((), 0).real
                signs = tuple(signs[sites[m % n] + m // n * n] for m in range(modes))
                return Match(problem, scale, shift, sites, signs)
    raise ValueError(
        "No Ketboard match for this operator. kw.nearest lists close ones, and newer "
        "releases of ketworks may know more benchmarks"
    )
