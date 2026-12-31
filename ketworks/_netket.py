"""Native NetKet operators. Imported only by the numerical interface."""

import math

import jax
import netket as nk
import numpy as np

from .models import Hubbard, J1J2


def graph(problem):
    diagonals = isinstance(problem, J1J2) and bool(problem.J2)
    return nk.graph.Graph(edges=list(problem._edges(diagonals)), n_nodes=problem.sites)


def _space(problem):
    if isinstance(problem, Hubbard):
        # NetKet's first spin block has sz = -1, whereas the download lists up first.
        return nk.hilbert.SpinOrbitalFermions(
            problem.sites, s=0.5, n_fermions_per_spin=(problem.n_down, problem.n_up)
        )
    return nk.hilbert.Spin(0.5, N=problem.sites, total_sz=float(problem.sz))


def hamiltonian(problem, hilbert=None):
    expected = _space(problem)
    if hilbert is None:
        hilbert = expected
    elif hilbert != expected:
        raise ValueError("Incompatible Hilbert space or sector")
    g = graph(problem)
    if isinstance(problem, Hubbard):
        return nk.operator.FermiHubbardJax(hilbert, g, t=1.0, U=float(problem.U))

    # NetKet Heisenberg acts with Pauli matrices. Disable the automatic
    # bipartite sign transformation even on the nearest-neighbor model.
    couplings = [0.25]
    if problem.J2:
        couplings.append(float(problem.J2 / 4))
    op = nk.operator.Heisenberg(
        hilbert, g, J=couplings, sign_rule=[False] * len(couplings)
    )
    if min(map(abs, couplings)) <= op.mel_cutoff:
        raise ValueError("Exchange too small for NetKet's matrix element cutoff")
    return op


def _precision(dtype):
    """Precision in which to compare. Integer operators are compared in float64."""
    return dtype if np.issubdtype(dtype, np.inexact) else np.dtype(float)


def _spin_matches(problem, op):
    if type(op) not in (nk.operator.LocalOperatorJax, nk.operator.LocalOperatorNumba):
        return False
    if op.constant != 0 or not math.isfinite(op.mel_cutoff):
        return False
    # Check all local matrix entries. No basis enumeration or sampled probes.
    expected = {(i, j): w for i, j, w in problem._edges(bool(problem.J2))}
    spin = np.array([[1, 0, 0, 0], [0, -1, 2, 0], [0, 2, -1, 0], [0, 0, 0, 1]]) / 4
    weights = (1, float(problem.J2))
    for pair, matrix in zip(op.acting_on, op.operators, strict=True):
        color = expected.pop(tuple(sorted(pair)), None)
        if color is None or abs(weights[color]) / 4 <= op.mel_cutoff:
            return False
        dense = matrix.toarray() if hasattr(matrix, "toarray") else matrix
        # A single-precision operator holds rounded couplings. Round the reference too.
        if not np.array_equal(
            dense, (weights[color] * spin).astype(_precision(dense.dtype))
        ):
            return False
    return not expected


def _fermion_matches(problem, op):
    # Compare normal-ordered strings, including both directions and both species.
    n = problem.sites
    terms, coefficients = [], []
    for i, j, _ in problem._edges():
        for offset in (0, n):
            a, b = i + offset, j + offset
            terms.extend([((a, 1), (b, 0)), ((b, 1), (a, 0))])
            coefficients.extend([-1.0, -1.0])
    for i in range(n):
        terms.append(((i, 1), (i, 0), (i + n, 1), (i + n, 0)))
        coefficients.append(float(problem.U))
    expected = type(op)(op.hilbert, terms, coefficients, dtype=_precision(op.dtype))

    def normalized(h):
        normal = h.to_normal_order()
        return dict(zip(normal.terms, normal.weights, strict=True))

    return normalized(op) == normalized(expected)


def matches(problem, op):
    if getattr(op, "hilbert", None) != _space(problem):
        return False
    if isinstance(problem, J1J2):
        return _spin_matches(problem, op)
    if type(op) in (
        nk.operator.FermionOperator2ndJax,
        nk.operator.FermionOperator2ndNumba,
    ):
        return _fermion_matches(problem, op)
    if type(op) is not nk.operator.FermiHubbardJax:
        return False
    # This optimized type exposes no term list. Compare the complete JAX
    # representation to a freshly built reference in the same NetKet version.
    actual, structure = jax.tree.flatten(op)
    expected, reference = jax.tree.flatten(hamiltonian(problem))
    return structure == reference and all(
        np.array_equal(a, b) for a, b in zip(actual, expected, strict=True)
    )
