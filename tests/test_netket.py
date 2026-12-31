"""Integration checks against native NetKet. Run on CPU in a separate CI job."""

from importlib.util import find_spec
import unittest

import ketworks as kw
from ketworks.catalogue import _catalogue

if find_spec("netket"):
    import netket as nk
    import numpy as np


def reference_matrix(problem, hi):
    """Direct action on a tiny occupation basis, including the fermionic parity string."""
    spec = problem.hamiltonian()
    rows = np.asarray(hi.all_states())
    lookup = {tuple(x): i for i, x in enumerate(rows)}
    matrix = np.zeros((len(rows), len(rows)))
    n = problem.sites
    for i, x in enumerate(rows):
        if spec["kind"] == "spin":
            for a, b, j in spec["bonds"]:
                j = 0.5 if j == "1/2" else j
                matrix[i, i] += j * x[a] * x[b] / 4
                if x[a] != x[b]:
                    y = x.copy()
                    y[a], y[b] = x[b], x[a]
                    matrix[i, lookup[tuple(y)]] += j / 2
        else:
            matrix[i, i] = spec["U"] * np.dot(x[:n], x[n:])
            for a, b, t in spec["bonds"]:
                for k in (0, n):
                    if x[a + k] == x[b + k]:
                        continue
                    y = x.copy()
                    y[a + k], y[b + k] = x[b + k], x[a + k]
                    odd = int(x[a + k + 1 : b + k].sum()) % 2
                    matrix[i, lookup[tuple(y)]] += t if odd else -t
    return matrix


@unittest.skipUnless(
    find_spec("netket"), "Install the netket extra for native operator tests"
)
class NativeOperators(unittest.TestCase):
    def test_six_native_round_trips(self):
        for i in range(1, 7):
            p = kw.benchmark(f"KW-{i:04d}")
            with self.subTest(code=p.id):
                op = p.hamiltonian(backend="netket")
                self.assertIsInstance(op, nk.operator.DiscreteJaxOperator)
                self.assertEqual(kw.identify(op), p)
                # Build an independent NetKet graph using distances and colors.
                graph = nk.graph.Hypercube(
                    length=p.L,
                    n_dim=2,
                    pbc=p.pbc,
                    max_neighbor_order=2 if i == 1 else 1,
                )
                if i in (2, 6):
                    external = nk.operator.FermiHubbardJax(
                        op.hilbert, graph, t=1.0, U=8.0
                    )
                elif i == 1:
                    external = (
                        nk.operator.Heisenberg(
                            op.hilbert, graph, J=[1.0, 0.5], sign_rule=[False, False]
                        )
                        / 4
                    )
                else:
                    external = (
                        nk.operator.Heisenberg(op.hilbert, graph, sign_rule=False) / 4
                    )
                self.assertEqual(kw.identify(external), p)
                p.check_hamiltonian(external)

    def test_whole_catalogue_round_trips(self):
        # Larger lattices repeat the same construction and only take longer.
        problems = [p for p in _catalogue()[1] if p.sites <= 144]
        self.assertGreater(len(problems), 80)
        for p in problems:
            with self.subTest(code=p.id):
                self.assertEqual(kw.identify(p.hamiltonian(backend="netket")), p)

    def test_matrix_elements(self):
        cases = [
            kw.models.J1J2(L=3, J2=0.5, sz=0.5),
            kw.models.Heisenberg(L=3, pbc=False, sz=-0.5),
            kw.models.Hubbard(L=3, n_up=2, n_down=1, U=4),
        ]
        for problem in cases:
            with self.subTest(problem=problem):
                op = problem.hamiltonian(backend="netket")
                if isinstance(problem, kw.models.Hubbard):
                    self.assertEqual(op.hilbert.n_fermions_per_spin, (1, 2))
                else:
                    self.assertEqual(
                        sum(op.hilbert.all_states()[0]), 2 * float(problem.sz)
                    )
                np.testing.assert_array_equal(
                    op.to_dense(), reference_matrix(problem, op.hilbert)
                )

    def test_netket_expectation(self):
        problem = kw.models.J1J2(L=3, J2="1/2", sz="1/2")
        op = problem.hamiltonian(backend="netket")
        state = nk.vqs.FullSumState(
            op.hilbert, nk.models.RBM(alpha=1, param_dtype=float), seed=16
        )
        psi = np.asarray(state.to_array())
        target = np.vdot(psi, reference_matrix(problem, op.hilbert) @ psi)
        np.testing.assert_allclose(state.expect(op).mean, target, rtol=1e-6)

    def test_existing_hilbert_space_and_mismatches(self):
        problem = kw.benchmark("KW-0004")
        hi = nk.hilbert.Spin(0.5, N=36, total_sz=0)
        op = problem.hamiltonian(backend="netket", hilbert=hi)
        self.assertIs(op.hilbert, hi)
        problem.check_hamiltonian(op.to_numba_operator())
        for bad in (
            op * 4,
            op + 1,
            nk.operator.Heisenberg(hi, problem.graph(), sign_rule=True) / 4,
            problem.replace(pbc=False).hamiltonian(backend="netket"),
            problem.replace(sz=1).hamiltonian(backend="netket"),
        ):
            with self.assertRaises(ValueError):
                problem.check_hamiltonian(bad)
        with self.assertRaises(ValueError):
            problem.hamiltonian(
                backend="netket", hilbert=nk.hilbert.Spin(0.5, N=36, total_sz=1)
            )
        with self.assertRaises(ValueError):
            kw.identify(
                kw.benchmark("KW-0006").replace(U=7).hamiltonian(backend="netket")
            )

    def test_fermion_strings(self):
        problem = kw.benchmark("KW-0006")
        hi = problem.hamiltonian(backend="netket").hilbert
        n = problem.sites
        terms, weights = [], []
        for a, b in nk.graph.Hypercube(length=8, n_dim=2, pbc=True).edges():
            for k in (0, n):
                terms.extend([((a + k, 1), (b + k, 0)), ((b + k, 1), (a + k, 0))])
                weights.extend([-1.0, -1.0])
        for i in range(n):
            terms.append(((i + n, 1), (i + n, 0), (i, 1), (i, 0)))
            weights.append(8.0)
        op = nk.operator.FermionOperator2nd(hi, terms, weights)
        self.assertEqual(kw.identify(op), problem)
        weights[0] = 1.0
        with self.assertRaises(ValueError):
            kw.identify(nk.operator.FermionOperator2nd(hi, terms, weights))

    def test_numpy_parameters(self):
        for scalar in (np.float64, np.float32):
            p = kw.models.J1J2(L=np.int64(10), J2=scalar(0.5))
            self.assertEqual(p.id, "KW-0001")
            self.assertIs(type(p.L), int)
            self.assertEqual(p.replace(J2=scalar(0.45)), p.replace(J2="9/20"))
        p = kw.models.Hubbard(
            L=8, U=np.int32(8), n_up=np.int64(28), n_down=np.int64(28)
        )
        self.assertEqual(p.id, "KW-0006")
        p.check_hamiltonian(p.hamiltonian())
        with self.assertRaises(ValueError):
            kw.models.J1J2(L=4, J2=np.bool_(True))

    def test_single_precision_operators(self):
        spin = kw.models.J1J2(L=4, J2=0.45)
        hi, graph = spin.hamiltonian(backend="netket").hilbert, spin.graph()
        fermions = kw.models.Hubbard(L=3, U=0.1, n_up=1, n_down=1)
        for dtype in (np.float32, np.float64):
            op = nk.operator.Heisenberg(
                hi, graph, J=[0.25, 0.1125], sign_rule=[False, False], dtype=dtype
            )
            with self.subTest(dtype=dtype):
                self.assertEqual(op.dtype, dtype)
                spin.check_hamiltonian(op)
                with self.assertRaises(ValueError):
                    spin.replace(J2=0.451).check_hamiltonian(op)
        n = fermions.sites
        terms, weights = [], []
        for a, b in fermions.graph().edges():
            for k in (0, n):
                terms.extend([((a + k, 1), (b + k, 0)), ((b + k, 1), (a + k, 0))])
                weights.extend([-1.0, -1.0])
        for i in range(n):
            terms.append(((i, 1), (i, 0), (i + n, 1), (i + n, 0)))
            weights.append(0.1)
        hi = fermions.hamiltonian(backend="netket").hilbert
        for dtype in (np.float32, np.float64):
            op = nk.operator.FermionOperator2nd(hi, terms, weights, dtype=dtype)
            with self.subTest(dtype=dtype):
                fermions.check_hamiltonian(op)
                with self.assertRaises(ValueError):
                    fermions.replace(U=0.11).check_hamiltonian(op)
