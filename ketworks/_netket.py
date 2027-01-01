"""Native NetKet operators. Imported only by the numerical interface."""

import netket as nk
import numpy as np

from .compare import SINGLE, Expansion, add_boson_hop
from .models import TV, BoseHubbard, Hubbard, Ising, _Exchange


def graph(problem):
    edges = [(i, j, c) for i, j, c, _ in problem._bonds()]
    return nk.graph.Graph(edges=edges, n_nodes=problem.sites)


def hilbert(problem):
    n = problem.sites
    if isinstance(problem, Hubbard):
        # NetKet's first spin block has sz = -1, whereas the download lists up first.
        return nk.hilbert.SpinOrbitalFermions(
            n, s=0.5, n_fermions_per_spin=(problem.n_down, problem.n_up)
        )
    if isinstance(problem, TV):
        return nk.hilbert.SpinOrbitalFermions(n, n_fermions=problem.n)
    if isinstance(problem, BoseHubbard):
        # All particles may share a site, so this maximum cuts nothing off.
        return nk.hilbert.Fock(n_max=problem.n, N=n, n_particles=problem.n)
    if isinstance(problem, Ising):
        return nk.hilbert.Spin(0.5, N=n)
    return nk.hilbert.Spin(0.5, N=n, total_sz=float(problem.sz))


def _sign_rule(problem):
    """For each coupling, whether its bonds join the two sublattices of the first one."""
    bonds = [(i, j, c) for i, j, c, _ in problem._bonds()]
    links = [[] for _ in range(problem.sites)]
    for i, j, c in bonds:
        if c == 0:
            links[i].append(j)
            links[j].append(i)
    side = [None] * problem.sites
    for root in range(problem.sites):
        stack = [root] if side[root] is None else []
        side[root] = side[root] or 0
        while stack:
            i = stack.pop()
            for j in links[i]:
                if side[j] is None:
                    side[j] = 1 - side[i]
                    stack.append(j)
    joins = [set() for _ in problem._weights()]
    for i, j, c in bonds:
        joins[c].add(side[i] != side[j])
    if joins[0] != {True} or any(len(x) > 1 for x in joins):
        raise ValueError("The sign rule needs two sublattices")
    return [True in x for x in joins]


def hamiltonian(problem, space=None, sign_rule=False):
    expected = hilbert(problem)
    if space is None:
        space = expected
    elif space != expected:
        raise ValueError("Incompatible Hilbert space or sector")
    if sign_rule and not isinstance(problem, _Exchange):
        raise ValueError("The sign rule applies to exchange models")
    g = graph(problem)
    if isinstance(problem, Ising):
        return nk.operator.IsingJax(space, g, h=float(problem.h), J=-1.0)
    if isinstance(problem, BoseHubbard):
        return nk.operator.BoseHubbardJax(space, g, U=float(problem.U), J=1.0)

    weights = [float(w) for w in problem._weights()]
    hopping = {(i, j): weights[c] * s for i, j, c, s in problem._bonds()}
    if isinstance(problem, Hubbard):
        t = [hopping[tuple(sorted(e))] for e in g.edges()]
        t = 1.0 if all(x == 1 for x in t) else t
        return nk.operator.FermiHubbardJax(space, g, t=t, U=float(problem.U))
    if isinstance(problem, TV):
        terms, coefficients = [], []
        for (i, j), t in hopping.items():
            terms.extend([((i, 1), (j, 0)), ((j, 1), (i, 0))])
            terms.append(((i, 1), (i, 0), (j, 1), (j, 0)))
            coefficients.extend([-t, -t, float(problem.V)])
        return nk.operator.FermionOperator2ndJax(space, terms, coefficients)

    # NetKet Heisenberg acts with Pauli matrices. Its automatic sign rule depends on the
    # graph, so always state the rule.
    couplings = [w / 4 for w in weights]
    op = nk.operator.Heisenberg(
        space,
        g,
        J=couplings,
        sign_rule=_sign_rule(problem) if sign_rule else [False] * len(couplings),
    )
    if min(map(abs, couplings)) <= op.mel_cutoff:
        raise ValueError("Exchange too small for NetKet's matrix element cutoff")
    return op


def _expansion(hilbert):
    """Empty expansion on a NetKet Hilbert space."""
    if type(hilbert) is nk.hilbert.Spin and len(hilbert.local_states) == 2:
        n, constraint = hilbert.size, hilbert.constraint
        if constraint is None:
            return Expansion(("spin", n, None))
        if type(constraint) is nk.hilbert.constraint.SumConstraint:
            return Expansion(("spin", n, (round((constraint.sum_value + n) / 2),)))
    elif type(hilbert) is nk.hilbert.SpinOrbitalFermions:
        species = {None: 1, 0.5: 2}.get(hilbert.spin)
        counts = hilbert.n_fermions_per_spin or (None,) * (species or 0)
        # A total number shared by both spins is a constraint of its own.
        shared = hilbert.n_fermions is not None and None in counts
        if species == len(counts) and not shared:
            # Up modes first, as in the download.
            return Expansion(("fermion", hilbert.n_orbitals, tuple(counts[::-1])))
    elif type(hilbert) is nk.hilbert.Fock:
        n = hilbert.n_particles
        if n is not None and hilbert.n_max >= n:
            return Expansion(("boson", hilbert.size, (n,)))
    raise ValueError(f"Unsupported or truncated Hilbert space {hilbert}")


def _add_matrix(out, sites, matrix, paulis, scale):
    """Decompose the matrix of a local operator. The first site is the slowest index."""
    k = len(sites)
    tensor = np.asarray(matrix, dtype=complex).reshape((2,) * (2 * k))
    basis = np.stack([paulis[p] for p in "IXYZ"])
    letters = "".join(chr(97 + i) for i in range(2 * k))
    ops = ",".join(f"{chr(65 + i)}{letters[i]}{letters[k + i]}" for i in range(k))
    result = "".join(chr(65 + i) for i in range(k))
    coefficients = np.einsum(
        f"{letters},{ops}->{result}", tensor, *[basis.conj() / 2] * k, optimize=True
    )
    for index in zip(*np.nonzero(coefficients)):
        key = tuple(sorted((int(s), "IXYZ"[p]) for s, p in zip(sites, index) if p))
        out.add(key, scale * complex(coefficients[index]))


def _check_cutoff(values, cutoff):
    # NetKet can suppress connections while retaining the original matrices.
    # In that case a decomposition of those matrices cannot certify the action.
    magnitudes = np.abs(values)
    if (
        not np.isfinite(cutoff)
        or cutoff < 0
        or np.any((magnitudes > 0) & (magnitudes <= cutoff))
    ):
        raise ValueError("Matrix element cutoff may change the operator")


def _add(out, op, scale):
    n = out.space[1]
    kind = out.space[0]
    if hasattr(op, "dtype") and np.dtype(op.dtype) in (np.float32, np.complex64):
        out.accuracy = SINGLE
    if isinstance(op, nk.operator.SumOperator):
        for part, c in zip(op.operators, np.asarray(op.coefficients)):
            _add(out, part, scale * complex(c))
    elif kind == "spin" and isinstance(
        op, (nk.operator.LocalOperatorJax, nk.operator.LocalOperatorNumba)
    ):
        z = np.diag(np.asarray(op.hilbert.local_states, dtype=complex))
        x = np.array([[0, 1], [1, 0]], dtype=complex)
        paulis = {"I": np.eye(2), "X": x, "Y": 1j * x @ z, "Z": z}
        _check_cutoff(op.constant, op.mel_cutoff)
        out.add((), scale * complex(op.constant))
        for sites, matrix in zip(op.acting_on, op.operators, strict=True):
            dense = matrix.toarray() if hasattr(matrix, "toarray") else matrix
            _check_cutoff(dense, op.mel_cutoff)
            _add_matrix(out, sites, dense, paulis, scale)
    elif kind == "spin" and isinstance(
        op, (nk.operator.PauliStringsJax, nk.operator.PauliStringsNumba)
    ):
        _check_cutoff(np.asarray(op.weights), op._cutoff)
        for string, w in zip(op.operators, np.asarray(op.weights), strict=True):
            key = tuple((i, p) for i, p in enumerate(str(string)) if p != "I")
            out.add(key, scale * complex(w))
    elif kind == "spin" and isinstance(
        op, (nk.operator.IsingJax, nk.operator.IsingNumba)
    ):
        for i, j in np.asarray(op.edges).tolist():
            out.add(tuple(sorted([(i, "Z"), (j, "Z")])), scale * complex(op.J))
        for i in range(n):
            # NetKet replaces a vanishing field by a placeholder.
            h = 0 if type(op.h).__name__ == "StaticZero" else complex(op.h)
            out.add(((i, "X"),), -scale * h)
    elif kind == "boson" and isinstance(
        op, (nk.operator.BoseHubbardJax, nk.operator.BoseHubbardNumba)
    ):
        u, v, t, mu = (complex(x) for x in (op.U, op.V, op.J, op.mu))
        for i, j in np.asarray(op.edges).tolist():
            i, j = sorted((i, j))
            add_boson_hop(out, i, j, -scale * t)
            if v:
                out.add(((i, "n"), (j, "n")), scale * v)
        for i in range(n):
            out.add(((i, "n(n-1)"),), scale * u / 2)
        out.add((), -scale * mu * out.space[2][0])
    elif kind == "fermion" and isinstance(
        op, (nk.operator.FermionOperator2ndJax, nk.operator.FermionOperator2ndNumba)
    ):
        species = len(out.space[2])
        _check_cutoff(np.asarray(op.weights), op._cutoff)
        for word, w in zip(op.terms, np.asarray(op.weights), strict=True):
            modes = [((int(m) + (species - 1) * n) % (species * n), d) for m, d in word]
            out.add_word(modes, scale * complex(w))
    elif kind == "fermion" and type(op) is nk.operator.FermiHubbardJax:
        _add_hubbard(out, op, scale)
    else:
        raise ValueError(f"Unsupported NetKet operator {type(op).__name__}")


def _add_hubbard(out, op, scale):
    # This class exposes no terms. Its data hold, for each mode b, the row of modes a with
    # c†_a c_b, and the matrix of n_up n_down. Refuse any other layout.
    n, data = out.space[1], op._operator_data
    sectors = {(part, key) for part in data for key in data[part]}
    hop, repulsion = ("offdiag", (2, (0, 1))), ("mixed_diag", (4, ((1, 0),)))
    if not sectors <= {hop, repulsion}:
        raise ValueError("Unsupported layout of FermiHubbardJax")
    if hop in sectors:
        rows, create, weights = data[hop[0]][hop[1]]
        rows = np.asarray(rows.todense() if hasattr(rows, "todense") else rows)
        create, weights = np.asarray(create), np.asarray(weights)
        for b, row in enumerate(rows.tolist()):
            for (a,), w in zip(
                create[row].tolist(), weights[row].tolist(), strict=True
            ):
                if w:
                    out.add_word(((a, 1), (b, 0)), scale * w)
                    out.add_word(((a + n, 1), (b + n, 0)), scale * w)
    if repulsion in sectors:
        *index, matrix = data[repulsion[0]][repulsion[1]]
        if any(x is not None for x in index):
            raise ValueError("Unsupported layout of FermiHubbardJax")
        matrix = np.asarray(matrix)
        for i, j in zip(*np.nonzero(matrix)):
            word = ((i, 1), (i, 0), (j + n, 1), (j + n, 0))
            out.add_word([(int(m), d) for m, d in word], scale * complex(matrix[i, j]))


def expand(op):
    if not isinstance(op, nk.operator.DiscreteOperator):
        raise ValueError(f"Expected a NetKet operator, got {type(op).__name__}")
    out = _expansion(op.hilbert)
    _add(out, op, 1)
    return out
