"""Square-lattice Hamiltonians. Keep exact parameters until numerical conversion."""

from dataclasses import dataclass, replace
from fractions import Fraction
from numbers import Integral, Real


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


def _encode(q):
    return int(q) if q.denominator == 1 else str(q)


@dataclass(frozen=True, kw_only=True)
class _Square:
    L: int
    pbc: bool = True

    def __post_init__(self):
        if not _is_int(self.L) or self.L < 3 or type(self.pbc) is not bool:
            raise ValueError("Expected integer L >= 3 and boolean pbc")
        object.__setattr__(self, "L", int(self.L))

    @property
    def sites(self):
        return self.L**2

    @property
    def id(self):
        """Short ID for a catalogue entry, or None for a custom problem."""
        from .catalogue import _catalogue

        return _catalogue()[1].get(self)

    def replace(self, **changes):
        """Return a new problem. Resolve its ID from the new physical parameters."""
        return replace(self, **changes)

    def _edges(self, diagonals=False):
        # Positive axial directions and the two upward diagonals count each
        # undirected bond once for L >= 3. Sorting fixes the serialization.
        steps = [(1, 0, 0), (0, 1, 0)]
        if diagonals:
            steps.extend([(1, 1, 1), (-1, 1, 1)])
        for i in range(self.sites):
            y, x = divmod(i, self.L)
            for dx, dy, color in steps:
                a, b = x + dx, y + dy
                if self.pbc or (0 <= a < self.L and 0 <= b < self.L):
                    j = (b % self.L) * self.L + a % self.L
                    yield min(i, j), max(i, j), color

    def graph(self):
        """NetKet spatial graph, with edge colors 0 (axial) and 1 (diagonal)."""
        from ._netket import graph

        return graph(self)

    def hamiltonian(self, *, backend="spec", hilbert=None):
        """Return the exact operator dictionary or opt into a native NetKet operator.

        The default is the operator section of the JSON download. Only
        backend="netket" accepts an existing NetKet Hilbert space.
        """
        if backend == "spec":
            if hilbert is not None:
                raise ValueError('hilbert requires backend="netket"')
            return self.spec()
        if backend != "netket":
            raise ValueError('Expected backend="spec" or backend="netket"')

        from ._netket import hamiltonian

        return hamiltonian(self, hilbert)

    def check_hamiltonian(self, operator):
        """Check an exact operator dictionary or a supported NetKet operator."""
        if isinstance(operator, dict):
            from .catalogue import fingerprint

            if fingerprint(operator) != fingerprint(self.spec()):
                raise ValueError("Different Hamiltonian specification")
            return

        from ._netket import matches

        if not matches(self, operator):
            raise ValueError(
                "Different Hamiltonian, basis, sector or unsupported NetKet representation"
            )


@dataclass(frozen=True, kw_only=True)
class J1J2(_Square):
    """Heisenberg exchange with spin S = σ/2 in units of J₁ = 1."""

    J2: Fraction = Fraction(0)
    sz: Fraction = Fraction(0)

    def __post_init__(self):
        super().__post_init__()
        object.__setattr__(self, "J2", _rational(self.J2))
        object.__setattr__(self, "sz", _rational(self.sz))
        n_up = self.sz + Fraction(self.sites, 2)
        if n_up.denominator != 1 or not 0 <= n_up <= self.sites:
            raise ValueError("Incompatible total sz for this number of spin-1/2 sites")

    def spec(self):
        weights = (1, _encode(self.J2))
        bonds = sorted([a, b, weights[c]] for a, b, c in self._edges(bool(self.J2)))
        return dict(
            kind="spin",
            sites=self.sites,
            counts=[int(self.sz + Fraction(self.sites, 2))],
            bonds=bonds,
        )


def Heisenberg(*, L, pbc=True, sz=0):
    """Nearest-neighbor square Heisenberg model with J = 1."""
    return J1J2(L=L, pbc=pbc, sz=sz)


@dataclass(frozen=True, kw_only=True)
class Hubbard(_Square):
    """Spinful nearest-neighbor Hubbard model with t = 1."""

    U: Fraction
    n_up: int
    n_down: int

    def __post_init__(self):
        super().__post_init__()
        object.__setattr__(self, "U", _rational(self.U))
        if any(
            not _is_int(n) or not 0 <= n <= self.sites for n in (self.n_up, self.n_down)
        ):
            raise ValueError(
                "Expected integer particle counts between zero and the site count"
            )
        object.__setattr__(self, "n_up", int(self.n_up))
        object.__setattr__(self, "n_down", int(self.n_down))

    def spec(self):
        bonds = sorted([a, b, 1] for a, b, _ in self._edges())
        return dict(
            kind="hubbard",
            sites=self.sites,
            counts=[self.n_up, self.n_down],
            bonds=bonds,
            U=_encode(self.U),
        )
