"""Finite clusters of the lattices on Ketboard, with exact site and bond numbering."""

from itertools import product
from math import prod

# Each lattice has a dimension, the positions of the sites in a cell, and one list of bonds per
# neighbor shell. A bond (a, b, d) joins site a of a cell to site b of the cell displaced by d.
# Every undirected bond appears once. Displacements count primitive vectors: a1 and a2 enclose
# 90 degrees on the square lattice and 60 degrees on the triangular, honeycomb and kagome
# lattices. The pyrochlore vectors are e1 = (1, 1, 0), e2 = (0, 1, 1) and e3 = (1, 0, 1).
_TRIANGLE = [(1, 0), (0, 1), (1, -1)]
LATTICES = {
    "chain": (1, ("0",), [[(0, 0, (1,))], [(0, 0, (2,))]]),
    "square": (
        2,
        ("0",),
        [[(0, 0, (1, 0)), (0, 0, (0, 1))], [(0, 0, (1, 1)), (0, 0, (-1, 1))]],
    ),
    "triangular": (
        2,
        ("0",),
        [
            [(0, 0, d) for d in _TRIANGLE],
            [(0, 0, (1, 1)), (0, 0, (2, -1)), (0, 0, (-1, 2))],
        ],
    ),
    "honeycomb": (
        2,
        ("0", "(a1 + a2)/3"),
        [
            [(0, 1, (0, 0)), (0, 1, (-1, 0)), (0, 1, (0, -1))],
            [(s, s, d) for s in (0, 1) for d in _TRIANGLE],
        ],
    ),
    "kagome": (
        2,
        ("0", "a1/2", "a2/2"),
        [
            [(0, 1, (0, 0)), (0, 2, (0, 0)), (1, 2, (0, 0))]
            + [(0, 1, (-1, 0)), (0, 2, (0, -1)), (1, 2, (1, -1))]
        ],
    ),
    "pyrochlore": (
        3,
        ("0", "e1/2", "e2/2", "e3/2"),
        [
            [(a, b, (0, 0, 0)) for a in range(4) for b in range(a + 1, 4)]
            + [(0, 1, (-1, 0, 0)), (0, 2, (0, -1, 0)), (0, 3, (0, 0, -1))]
            + [(1, 2, (1, -1, 0)), (1, 3, (1, 0, -1)), (2, 3, (0, 1, -1))]
        ],
    ),
}


def reduced_periods(vectors):
    """Triangular basis of the lattice of periods: row k has zeros after column k.

    The result only depends on the cluster, not on the choice of period vectors.
    """
    rows = [list(v) for v in vectors]
    n = len(rows)
    for k in reversed(range(n)):
        while True:
            live = [r for r in rows[: k + 1] if r[k]]
            if not live:
                raise ValueError("Expected linearly independent period vectors")
            pivot = min(live, key=lambda r: abs(r[k]))
            if len(live) == 1:
                break
            for r in live:
                if r is not pivot:
                    q = r[k] // pivot[k]
                    r[:] = [x - q * y for x, y in zip(r, pivot)]
        if pivot[k] < 0:
            pivot[:] = [-x for x in pivot]
        rows.remove(pivot)
        rows.insert(k, pivot)
    for k in range(n):
        for j in reversed(range(k)):
            q = rows[k][j] // rows[j][j]
            rows[k] = [x - q * y for x, y in zip(rows[k], rows[j])]
    return tuple(map(tuple, rows))


class Cluster:
    """Cells x + L1*y + L1*L2*z of a lattice, with the sites of a cell consecutive."""

    def __init__(self, lattice, periods, boundary):
        self.dim, self.basis, self.shells = LATTICES[lattice]
        self.periods, self.boundary = periods, boundary
        self.lengths = [periods[k][k] for k in range(self.dim)]
        self.sites = prod(self.lengths) * len(self.basis)

    def site(self, cell, s=0):
        """Index of a site and the sign from antiperiodic boundaries, or None outside."""
        cell, sign = list(cell), 1
        for k in reversed(range(self.dim)):
            q = cell[k] // self.lengths[k]
            if q and self.boundary[k] is False:
                return None
            if q % 2 and self.boundary[k] == "anti":
                sign = -sign
            cell = [x - q * y for x, y in zip(cell, self.periods[k])]
        index = 0
        for k in reversed(range(self.dim)):
            index = index * self.lengths[k] + cell[k]
        return index * len(self.basis) + s, sign

    def cells(self):
        for cell in product(*(range(n) for n in reversed(self.lengths))):
            yield cell[::-1]

    def bonds(self, shells):
        """Yield (i, j, shell, sign) with i < j, once per undirected bond."""
        for cell in self.cells():
            for shell in range(shells):
                for a, b, d in self.shells[shell]:
                    end = self.site([x + y for x, y in zip(cell, d)], b)
                    if end is not None:
                        i, j = self.site(cell, a)[0], end[0]
                        yield min(i, j), max(i, j), shell, end[1]

    def is_simple(self, shells):
        """Whether no bond closes on itself or doubles another one across the boundary."""
        # Translations act on the periodic directions, so one row of cells per open
        # direction is enough. Displacements reach at most two cells.
        corner = [
            range(min(n, 3) if b is False else 1)
            for n, b in zip(self.lengths, self.boundary)
        ]
        seen = set()
        for cell in product(*corner):
            for shell in range(shells):
                for a, b, d in self.shells[shell]:
                    for s, e, step in ((a, b, d), (b, a, [-x for x in d])):
                        end = self.site([x + y for x, y in zip(cell, step)], e)
                        start = self.site(cell, s)[0]
                        if end is None:
                            continue
                        if end[0] == start or (start, end[0]) in seen:
                            return False
                        seen.add((start, end[0]))
        return True

    def order(self):
        """Describe the numbering of the sites."""
        n, names = self.lengths, "xyz"[: self.dim]
        cell = names[0]
        for k in range(1, self.dim):
            cell += " + " + "*".join([str(m) for m in n[:k]] + [names[k]])
        if len(self.basis) == 1:
            text = f"i = {cell}, zero-based"
        else:
            text = f"i = s + {len(self.basis)}*({cell}), zero-based"
        if self.dim > 1:
            vectors = "e1 e2 e3" if self.dim == 3 else "a1 a2"
            text += ", cell at " + " + ".join(
                f"{x}*{v}" for x, v in zip(names, vectors.split())
            )
        if len(self.basis) > 1:
            text += ", s = 0, 1, ... at " + ", ".join(self.basis)
        if any(self.periods[k][j] for k in range(self.dim) for j in range(k)):
            text += f", 0 <= {names[-1]} < {n[-1]} etc., periods " + ", ".join(
                map(str, self.periods)
            )
        return text
