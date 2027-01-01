"""Lattice Hamiltonians. Keep exact parameters until numerical conversion."""

from dataclasses import dataclass, fields, replace
from fractions import Fraction
from numbers import Integral, Real

from .lattices import LATTICES, Cluster, reduced_periods


def _is_int(x):
    # NumPy integers are registered as Integral. Exclude bool, a subclass of int.
    return isinstance(x, Integral) and not isinstance(x, bool)


def _rational(x):
    if isinstance(x, bool) or not isinstance(x, (Real, str)):
        raise ValueError("Use an integer, finite decimal or fraction")
    try:
        return Fraction(str(x))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("Use an integer, finite decimal or fraction") from exc


def _encode(x):
    if isinstance(x, Fraction):
        return int(x) if x.denominator == 1 else str(x)
    return [_encode(y) for y in x] if isinstance(x, tuple) else x


def _collapse(values):
    """Write equal entries once, so that L=8 and L=(8, 8) are the same problem."""
    return values[0] if all(v == values[0] for v in values) else tuple(values)


@dataclass(frozen=True, kw_only=True)
class _Problem:
    """A model on a finite cluster.

    L counts unit cells: one integer, one per direction, or the period vectors of a
    tilted cluster. pbc is one boolean or one per direction. Fermion models also accept
    "anti" for a direction in which hopping across the boundary changes sign.
    """

    L: int | tuple
    pbc: bool | tuple = True
    lattice: str = "square"

    def __post_init__(self):
        if type(self.lattice) is not str or self.lattice not in LATTICES:
            raise ValueError(f"Expected a lattice among {', '.join(LATTICES)}")
        dim = LATTICES[self.lattice][0]
        pbc = self.pbc
        pbc = tuple(pbc) if isinstance(pbc, (tuple, list)) else (pbc,) * dim
        allowed = (True, False, "anti") if self._fermions else (True, False)
        if len(pbc) != dim or any(
            type(b) not in (bool, str) or b not in allowed for b in pbc
        ):
            raise ValueError(f"Expected pbc among {allowed}, once or per direction")
        L = tuple(self.L) if isinstance(self.L, (tuple, list)) else (self.L,) * dim
        if L and all(isinstance(v, (tuple, list)) for v in L):
            if len(L) != dim or any(
                len(v) != dim or not all(map(_is_int, v)) for v in L
            ):
                raise ValueError("Expected one integer period vector per direction")
            periods = reduced_periods([[int(x) for x in v] for v in L])
            tilted = any(periods[k][j] for k in range(dim) for j in range(k))
            if tilted and pbc != (True,) * dim:
                raise ValueError("A tilted cluster is periodic in every direction")
        else:
            if len(L) != dim or not all(_is_int(n) and n > 0 for n in L):
                raise ValueError("Expected positive integer lengths L")
            periods, tilted = [[0] * dim for _ in L], False
            for k, n in enumerate(L):
                periods[k][k] = int(n)
            periods = tuple(map(tuple, periods))
        L = periods if tilted else _collapse([periods[k][k] for k in range(dim)])
        object.__setattr__(self, "L", L)
        object.__setattr__(self, "pbc", _collapse(pbc))
        cluster = Cluster(self.lattice, periods, pbc)
        object.__setattr__(self, "_cluster", cluster)
        for f in fields(self):
            if f.type is Fraction:
                object.__setattr__(self, f.name, _rational(getattr(self, f.name)))
        if self._shells > len(cluster.shells):
            raise ValueError(
                f"No next-nearest neighbors defined on the {self.lattice} lattice"
            )
        if not cluster.is_simple(self._shells):
            raise ValueError("Lattice too small: a bond would be counted twice")

    _kind = "spin"
    _fermions = False
    _shells = 1
    unit = "t"

    @property
    def sites(self):
        return self._cluster.sites

    @property
    def id(self):
        """Short ID for a catalogue entry, or None for a custom problem."""
        from .catalogue import _catalogue

        return _catalogue()[1].get(self)

    def replace(self, **changes):
        """Return a new problem. Resolve its ID from the new physical parameters."""
        return replace(self, **changes)

    def describe(self):
        """The model and its arguments in the form stored in the catalogue."""
        return {
            "model": type(self).__name__,
            **{f.name: _encode(getattr(self, f.name)) for f in fields(self)},
        }

    def _weights(self):
        """Coupling of each bond color."""
        return (Fraction(1),)

    def _bonds(self):
        """Yield (i, j, color, sign) once per bond."""
        return self._cluster.bonds(self._shells)

    def _bond_list(self):
        weights = self._weights()
        return sorted([i, j, _encode(weights[c] * s)] for i, j, c, s in self._bonds())

    def _space(self):
        """Hilbert space in the form used by ketworks.compare, without building bonds."""
        return self._kind, self.sites, self._counts()

    def _counts(self):
        return None

    def _count(self, name, limit=None):
        n = getattr(self, name)
        if not _is_int(n) or n < 0 or (limit is not None and n > limit):
            raise ValueError(
                "Expected integer particle counts between zero and the site count"
            )
        object.__setattr__(self, name, int(n))

    def energies(self):
        """Current energies on Ketboard and from other methods. See kw.energies."""
        from .board import energies

        return energies(self)

    def graph(self):
        """NetKet graph of the lattice. Edge colors distinguish the couplings."""
        from ._netket import graph

        return graph(self)

    def hilbert(self):
        """NetKet Hilbert space with the sector: H.hilbert, without building the operator H."""
        from ._netket import hilbert

        return hilbert(self)

    def hamiltonian(self, *, backend="spec", hilbert=None, sign_rule=False):
        """Return the exact operator dictionary or opt into a native NetKet operator.

        The default is the operator section of the JSON download. Only
        backend="netket" accepts an existing NetKet Hilbert space and the sign rule.

        sign_rule=True rotates the spins of one sublattice by π about z (Marshall's rule), so
        that a wave function without signs can describe an antiferromagnet. The energies do
        not change. The nearest-neighbor bonds must join two sublattices.
        """
        if backend == "spec":
            if hilbert is not None or sign_rule:
                raise ValueError('hilbert and sign_rule require backend="netket"')
            return self.spec()
        if backend != "netket":
            raise ValueError('Expected backend="spec" or backend="netket"')

        from ._netket import hamiltonian

        return hamiltonian(self, hilbert, sign_rule)

    def check_hamiltonian(self, operator):
        """Check an exact operator dictionary or a supported NetKet operator."""
        if isinstance(operator, _Problem):
            operator = operator.spec()
        if isinstance(operator, dict):
            from .catalogue import fingerprint

            if fingerprint(operator) != fingerprint(self.spec()):
                raise ValueError("Different Hamiltonian specification")
            return

        from .compare import _reference, distance, expand, same

        a = expand(operator)
        b = _reference(self, a.accuracy)
        if not same(a, b):
            detail = (
                f"distance {distance(operator, self):.3g}"
                if a.space == b.space
                else "sector"
            )
            raise ValueError(
                f"Different Hamiltonian ({detail}). kw.identify allows other conventions"
            )


@dataclass(frozen=True, kw_only=True)
class _Exchange(_Problem):
    """Spin-1/2 exchange with S = σ/2 in a sector of total Sᶻ."""

    sz: Fraction = Fraction(0)

    convention = "S = Pauli/2, J S_i · S_j once per bond, no exchange sign reversal"

    def __post_init__(self):
        super().__post_init__()
        n_up = self.sz + Fraction(self.sites, 2)
        if n_up.denominator != 1 or not 0 <= n_up <= self.sites:
            raise ValueError("Incompatible total sz for this number of spin-1/2 sites")

    def _counts(self):
        return (int(self.sz + Fraction(self.sites, 2)),)

    def spec(self):
        return dict(
            kind="spin",
            sites=self.sites,
            counts=list(self._counts()),
            bonds=self._bond_list(),
        )


@dataclass(frozen=True, kw_only=True)
class J1J2(_Exchange):
    """Nearest and next-nearest neighbor exchange in units of J₁ = 1."""

    J2: Fraction = Fraction(0)

    @property
    def _shells(self):
        return 2 if self.J2 else 1

    @property
    def unit(self):
        return "J1" if self.J2 else "J"

    def _weights(self):
        return (Fraction(1), self.J2)[: self._shells]


def Heisenberg(*, L, pbc=True, sz=0, lattice="square"):
    """Nearest-neighbor Heisenberg model with J = 1."""
    return J1J2(L=L, pbc=pbc, sz=sz, lattice=lattice)


@dataclass(frozen=True, kw_only=True)
class ShastrySutherland(_Exchange):
    """Square-lattice exchange J with orthogonal dimers J' = 1.

    The plaquette with lower-left corner (x, y) carries the dimer (x, y)-(x+1, y+1) when
    x and y are even and (x+1, y)-(x, y+1) when both are odd.
    """

    J: Fraction

    unit = "J'"

    def __post_init__(self):
        super().__post_init__()
        lengths = self._cluster.lengths
        if self.lattice != "square" or self.pbc is not True or self._tilted:
            raise ValueError("Expected a periodic, untilted square lattice")
        if any(n % 2 or n < 4 for n in lengths):
            raise ValueError("Expected even lengths of at least four")

    @property
    def _tilted(self):
        return isinstance(self.L, tuple) and isinstance(self.L[0], tuple)

    def _weights(self):
        return (self.J, Fraction(1))

    def _bonds(self):
        yield from super()._bonds()
        for x, y in self._cluster.cells():
            if x % 2 == y % 2:
                a, b = (
                    ((x, y), (x + 1, y + 1)) if x % 2 == 0 else ((x + 1, y), (x, y + 1))
                )
                i, j = self._cluster.site(a)[0], self._cluster.site(b)[0]
                yield min(i, j), max(i, j), 1, 1


@dataclass(frozen=True, kw_only=True)
class Ising(_Problem):
    """Ferromagnetic transverse-field Ising model in Pauli matrices with J = 1."""

    h: Fraction

    unit = "J"
    convention = (
        "Pauli matrices, -J sigma^z_i sigma^z_j once per bond, -h sigma^x_i per site"
    )

    def spec(self):
        return dict(
            kind="ising", sites=self.sites, bonds=self._bond_list(), h=_encode(self.h)
        )


@dataclass(frozen=True, kw_only=True)
class Hubbard(_Problem):
    """Spinful Hubbard model with t = 1 and next-nearest-neighbor hopping t' = tp."""

    U: Fraction
    n_up: int
    n_down: int
    tp: Fraction = Fraction(0)

    _kind = "fermion"
    _fermions = True
    convention = (
        "Up modes then down modes, -t hopping both ways per spin, onsite U only"
    )

    def __post_init__(self):
        super().__post_init__()
        self._count("n_up", self.sites)
        self._count("n_down", self.sites)

    @property
    def _shells(self):
        return 2 if self.tp else 1

    def _weights(self):
        return (Fraction(1), self.tp)[: self._shells]

    def _counts(self):
        return self.n_up, self.n_down

    def spec(self):
        return dict(
            kind="hubbard",
            sites=self.sites,
            counts=[self.n_up, self.n_down],
            bonds=self._bond_list(),
            U=_encode(self.U),
        )


@dataclass(frozen=True, kw_only=True)
class TV(_Problem):
    """Spinless fermions with hopping t = 1 and nearest-neighbor repulsion V."""

    V: Fraction
    n: int

    _kind = "fermion"
    _fermions = True
    convention = "Modes in site order, -t hopping both ways, V n_i n_j once per bond"

    def __post_init__(self):
        super().__post_init__()
        self._count("n", self.sites)

    def _counts(self):
        return (self.n,)

    def spec(self):
        return dict(
            kind="spinless",
            sites=self.sites,
            counts=[self.n],
            bonds=self._bond_list(),
            V=_encode(self.V),
        )


@dataclass(frozen=True, kw_only=True)
class BoseHubbard(_Problem):
    """Bosons with hopping J = 1 and no limit on the occupation of a site."""

    U: Fraction
    n: int

    _kind = "boson"
    unit = "J"
    convention = (
        "-J hopping both ways, U/2 n_i (n_i - 1) per site, no occupation cutoff"
    )

    def __post_init__(self):
        super().__post_init__()
        self._count("n")

    def _counts(self):
        return (self.n,)

    def spec(self):
        return dict(
            kind="boson",
            sites=self.sites,
            counts=[self.n],
            bonds=self._bond_list(),
            U=_encode(self.U),
        )


MODELS = {
    m.__name__: m for m in (J1J2, ShastrySutherland, Ising, Hubbard, TV, BoseHubbard)
}
