"""Integration checks against native NetKet. Run on CPU in a separate CI job."""

from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
import re
import unittest

import ketworks as kw
from ketworks.catalogue import _catalogue

if find_spec("netket"):
    import netket as nk
    import numpy as np


def reference_matrix(problem, hi):
    """Direct action on a tiny occupation basis, including the fermionic parity string."""
    spec = problem.hamiltonian()
    kind, n = spec["kind"], problem.sites
    bonds = [(a, b, float(Fraction(w))) for a, b, w in spec["bonds"]]
    value = {k: float(Fraction(spec[k])) for k in ("U", "V", "h") if k in spec}
    rows = np.asarray(hi.all_states())
    lookup = {tuple(x): i for i, x in enumerate(rows)}
    matrix = np.zeros((len(rows), len(rows)))
    for i, x in enumerate(rows):

        def connect(y, element):
            matrix[i, lookup[tuple(y)]] += element

        if kind == "spin":
            for a, b, j in bonds:
                matrix[i, i] += j * x[a] * x[b] / 4
                if x[a] != x[b]:
                    y = x.copy()
                    y[a], y[b] = x[b], x[a]
                    connect(y, j / 2)
        elif kind == "ising":
            matrix[i, i] = -sum(j * x[a] * x[b] for a, b, j in bonds)
            for a in range(n):
                y = x.copy()
                y[a] = -x[a]
                connect(y, -value["h"])
        elif kind == "boson":
            matrix[i, i] = value["U"] / 2 * np.sum(x * (x - 1.0))
            for a, b, j in bonds:
                for c, d in ((a, b), (b, a)):
                    if x[d]:
                        y = x.copy()
                        y[c], y[d] = x[c] + 1, x[d] - 1
                        connect(y, -j * ((x[c] + 1) * x[d]) ** 0.5)
        else:
            blocks = (0, n) if kind == "hubbard" else (0,)
            if kind == "hubbard":
                matrix[i, i] = value["U"] * np.dot(x[:n], x[n:])
            else:
                matrix[i, i] = value["V"] * sum(x[a] * x[b] for a, b, _ in bonds)
            for a, b, t in bonds:
                for k in blocks:
                    if x[a + k] == x[b + k]:
                        continue
                    y = x.copy()
                    y[a + k], y[b + k] = x[b + k], x[a + k]
                    odd = int(x[a + k + 1 : b + k].sum()) % 2
                    connect(y, t if odd else -t)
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
                self.assertTrue(kw.identify(op).exact)
                self.assertEqual(kw.identify(op).problem, p)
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
                self.assertEqual(kw.identify(external).problem, p)
                p.check_hamiltonian(external)

    def test_whole_catalogue_round_trips(self):
        # Larger lattices repeat the same construction and only take longer.
        problems = [p for p in _catalogue()[1] if p.sites <= 108]
        self.assertGreater(len(problems), 150)
        for p in problems:
            with self.subTest(code=p.id):
                match = kw.identify(p.hamiltonian(backend="netket"))
                self.assertEqual((match.problem, match.exact), (p, True))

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

    def test_matrix_elements_of_every_model_and_lattice(self):
        m = kw.models
        # Lengths of all bonds are checked without NetKet. Each case compiles its operator,
        # so keep one per combination of terms, boundary and kind of cluster.
        cases = [
            m.J1J2(L=4, lattice="triangular", pbc=False, sz=6, J2=0.125),
            m.Heisenberg(L=((3, 0), (-2, 2)), lattice="kagome", sz=7),
            m.ShastrySutherland(L=4, J=0.8, sz=6),
            m.Ising(L=3, h=3),
            m.Hubbard(L=((3, 1), (-1, 3)), U=4, n_up=2, n_down=1),
            m.Hubbard(L=(3, 4), pbc=(True, "anti"), U=8, tp=-0.25, n_up=1, n_down=2),
            m.TV(L=(3, 4), pbc=(True, "anti"), V=1.5, n=2),
            m.BoseHubbard(L=3, U=17, n=3),
        ]
        for problem in cases:
            with self.subTest(problem=problem):
                op = problem.hamiltonian(backend="netket")
                expected = reference_matrix(problem, op.hilbert)
                np.testing.assert_allclose(op.to_dense(), expected, atol=1e-12)
                problem.check_hamiltonian(op)
                self.assertLess(kw.distance(op, problem), 1e-12)

    def test_distance_is_the_trace_norm(self):
        # Without a sector the definition can be evaluated on dense matrices.
        hi = nk.hilbert.Spin(0.5, N=4)
        x, y, z = (
            nk.operator.spin.sigmax,
            nk.operator.spin.sigmay,
            nk.operator.spin.sigmaz,
        )
        a = 0.3 * x(hi, 0) @ y(hi, 2) + z(hi, 1) @ z(hi, 3) - 2.0 * y(hi, 1)
        a = a + 0.7 * x(hi, 3) @ y(hi, 1) @ z(hi, 0)
        b = nk.operator.PauliStrings(
            hi, ["XIYI", "IZIZ", "IYII", "ZYIX", "IIII"], [0.1, 1.5, -2.0, 0.7, 0.25]
        )
        fermi = nk.hilbert.SpinOrbitalFermions(4)
        create, destroy = nk.operator.fermion.create, nk.operator.fermion.destroy
        c = create(fermi, 0) @ destroy(fermi, 2) + 0.4 * create(fermi, 3) @ create(
            fermi, 1
        )
        c = c + 2.0 * destroy(fermi, 1) @ create(fermi, 1) @ create(fermi, 2) @ destroy(
            fermi, 3
        )
        d = 0.5 * nk.operator.fermion.number(fermi, 1) - 1.0 * destroy(
            fermi, 2
        ) @ create(fermi, 0)
        for first, second in ((a, b), (c, d)):
            delta = first.to_dense() - second.to_dense()
            expected = (np.sum(np.abs(delta) ** 2) / len(delta)) ** 0.5
            self.assertAlmostEqual(kw.distance(first, second), expected)

    def test_same_operator_written_differently(self):
        m, op = kw.models, nk.operator
        ising = m.Ising(L=4, h=3)
        hi = ising.hamiltonian(backend="netket").hilbert
        bonds = ising.graph().edges()
        z, x = op.spin.sigmaz, op.spin.sigmax
        local = sum(
            (-1.0 * z(hi, i) @ z(hi, j) for i, j in bonds), start=op.LocalOperator(hi)
        )
        local = local - 3.0 * sum(
            (x(hi, i) for i in range(16)), start=op.LocalOperator(hi)
        )
        strings = ["".join("Z" if k in e else "I" for k in range(16)) for e in bonds]
        fields = ["".join("X" if k == i else "I" for k in range(16)) for i in range(16)]
        pauli = op.PauliStrings(hi, strings + fields, [-1.0] * len(bonds) + [-3.0] * 16)
        mixed = 0.5 * local + 0.5 * pauli
        native = op.Ising(hi, ising.graph(), h=3.0, J=-1.0)
        for other in (local, pauli, mixed, native, native.to_numba_operator()):
            with self.subTest(operator=type(other).__name__):
                ising.check_hamiltonian(other)
        self.assertAlmostEqual(kw.distance(native, ising.replace(h=2)), 4)

        spin = kw.benchmark("KW-0004")
        hi, g = spin.hamiltonian(backend="netket").hilbert, spin.graph()
        sm, sp = op.spin.sigmam, op.spin.sigmap
        flips = sum(
            (
                0.5 * (sp(hi, i) @ sm(hi, j) + sm(hi, i) @ sp(hi, j))
                + 0.25 * op.spin.sigmaz(hi, i) @ op.spin.sigmaz(hi, j)
                for i, j in g.edges()
            ),
            start=op.LocalOperator(hi, dtype=complex),
        )
        # A uniform field is a constant at total Sz = 0.
        field = sum(
            (op.spin.sigmaz(hi, i) for i in range(36)), start=op.LocalOperator(hi)
        )
        self.assertTrue(kw.identify(flips).exact)
        self.assertEqual(kw.identify(flips).problem, spin)
        self.assertEqual(kw.identify(flips + 0.7 * field).problem, spin)

        hubbard = kw.benchmark("KW-0006")
        H = hubbard.hamiltonian(backend="netket")
        hi, g = H.hilbert, hubbard.graph()
        c, cd, n = op.fermion.destroy, op.fermion.create, op.fermion.number
        hop, repulsion = 0.0, 0.0
        for i, j in g.edges():
            for s in (-1, 1):
                hop = hop + cd(hi, i, s) @ c(hi, j, s) + cd(hi, j, s) @ c(hi, i, s)
        for i in range(64):
            repulsion = repulsion + (n(hi, i, 1) - 0.5) @ (n(hi, i, -1) - 0.5)
        symmetric = -1.0 * hop + 8.0 * repulsion
        # The particle-hole symmetric form differs by U (N/4 - N_e/2) in the sector.
        self.assertAlmostEqual(
            kw.distance(symmetric, hubbard), 8 * abs(64 / 4 - 56 / 2)
        )
        match = kw.identify(symmetric)
        self.assertEqual(match.problem, hubbard)
        self.assertAlmostEqual(match.shift, 8 * (64 / 4 - 56 / 2))
        self.assertFalse(match.exact)
        self.assertTrue(kw.identify(symmetric - match.shift).exact)

    def test_no_benchmark_is_another_one_in_disguise(self):
        # Changes of convention must keep, say, periodic and antiperiodic rows apart. Some
        # of these pairs only differ in signs, which takes igraph to decide.
        problems = list(_catalogue()[1])
        for problem in problems:
            if problem.sites <= 128:
                with self.subTest(code=problem.id), self.assertRaises(ValueError):
                    kw.identify(problem, [p for p in problems if p != problem])

    def test_nearest_to_a_netket_operator(self):
        for problem, code in (
            (kw.models.J1J2(L=6, J2=0.52), "KW-0041"),
            (kw.models.Hubbard(L=8, U=7, n_up=28, n_down=28), "KW-0006"),
            (kw.models.Ising(L=12, pbc=False, h=2.9), "KW-0191"),
        ):
            with self.subTest(problem=problem):
                op = problem.hamiltonian(backend="netket")
                found = kw.nearest(op)
                self.assertEqual(found[0].problem.id, code)
                for a, b in zip(found, kw.nearest(problem), strict=True):
                    self.assertEqual(a.problem, b.problem)
                    self.assertAlmostEqual(a.distance, b.distance)
                shifted = kw.nearest(4.0 * op + 5.0) if code == "KW-0041" else found
                self.assertAlmostEqual(shifted[0].distance, found[0].distance)

    def test_identify_other_conventions(self):
        m, op = kw.models, nk.operator
        # NetKet's defaults: Pauli matrices, Marshall signs and its own site numbering.
        graph = nk.graph.Grid((6, 6), pbc=False)
        hi = nk.hilbert.Spin(0.5, N=36, total_sz=0)
        netket = op.Heisenberg(hi, graph, sign_rule=True) + 2.5
        with self.assertRaises(ValueError):
            kw.benchmark("KW-0005").check_hamiltonian(netket)
        match = kw.identify(netket)
        self.assertEqual(match.id, "KW-0005")
        self.assertFalse(match.exact)
        self.assertAlmostEqual(match.scale, 4)
        self.assertAlmostEqual(match.shift, 2.5)
        self.assertAlmostEqual(match.energy(4 * -21.0 + 2.5), -21.0)
        self.assertAlmostEqual(match.energy_per_site(4 * -21.0 + 2.5), -21.0 / 36)

        small = [
            (
                op.Heisenberg(
                    nk.hilbert.Spin(0.5, N=12, total_sz=0),
                    nk.graph.Grid((4, 3), pbc=False),
                ),
                m.Heisenberg(L=(3, 4), pbc=False),
            ),
            (
                op.Heisenberg(
                    nk.hilbert.Spin(0.5, N=12, total_sz=0),
                    nk.graph.Kagome((2, 2)),
                    sign_rule=False,
                ),
                m.Heisenberg(L=2, lattice="kagome"),
            ),
            (
                op.Ising(
                    nk.hilbert.Spin(0.5, N=12),
                    nk.graph.Grid((4, 3), pbc=False),
                    h=-2.0,
                    J=-2.0,
                ),
                m.Ising(L=(4, 3), pbc=False, h=1),
            ),
            (
                op.FermiHubbardJax(
                    nk.hilbert.SpinOrbitalFermions(
                        12, s=0.5, n_fermions_per_spin=(1, 2)
                    ),
                    nk.graph.Grid((4, 3), pbc=[True, True]),
                    t=[-2.0] * 24,
                    U=6.0,
                ),
                None,
            ),
        ]
        for operator, problem in small[:3]:
            with self.subTest(problem=problem):
                match = kw.identify(operator, [problem])
                self.check_map(operator, match)
        # Odd rings are not bipartite, so the sign of the hopping matters there.
        problem = m.Hubbard(L=(4, 3), U=3, n_up=2, n_down=1)
        with self.assertRaises(ValueError):
            kw.identify(small[3][0], [problem])
        # On a 4 x 4 torus it does not. Relabel the sites and flip the antiperiodic direction.
        problem = m.Hubbard(L=4, pbc=(True, "anti"), U=3, n_up=1, n_down=1)
        turned = {(i % 4 * 4 + i // 4): i for i in range(16)}
        hopping = {
            tuple(sorted((turned[i], turned[j]))): -2.0 * float(w)
            for i, j, w in problem.spec()["bonds"]
        }
        graph = nk.graph.Graph(edges=list(hopping), n_nodes=16)
        operator = op.FermiHubbardJax(
            problem.hamiltonian(backend="netket").hilbert,
            graph,
            t=[hopping[tuple(sorted(e))] for e in graph.edges()],
            U=6.0,
        )
        match = kw.identify(operator, [problem])
        self.assertAlmostEqual(match.scale, 2)
        self.check_map(operator, match)

    def check_map(self, operator, match):
        """The map must be exact, so both operators have the same spectrum."""
        problem = match.problem
        self.assertEqual(sorted(match.sites), list(range(problem.sites)))
        a = np.linalg.eigvalsh(operator.to_dense())
        b = np.linalg.eigvalsh(problem.hamiltonian(backend="netket").to_dense())
        np.testing.assert_allclose(a, match.scale * b + match.shift, atol=1e-9)

    def test_netket_expectation(self):
        problem = kw.models.J1J2(L=3, J2="1/2", sz="1/2")
        op = problem.hamiltonian(backend="netket")
        state = nk.vqs.FullSumState(
            op.hilbert, nk.models.RBM(alpha=1, param_dtype=float), seed=16
        )
        psi = np.asarray(state.to_array())
        target = np.vdot(psi, reference_matrix(problem, op.hilbert) @ psi)
        np.testing.assert_allclose(state.expect(op).mean, target, rtol=1e-6)

    def test_hilbert_space_and_sign_rule(self):
        for _, problem in sorted(_catalogue()[0].items()):
            problem = problem[0]
            self.assertEqual(problem.hilbert(), problem.hamiltonian(backend="netket").hilbert)
        for problem, rule in (
            (kw.models.Heisenberg(L=8, lattice="chain"), "J"),
            (kw.models.J1J2(L=8, lattice="chain", J2="2/5", sz=1), "J1, J2"),
            (kw.models.J1J2(L=(4, 3), pbc=(True, False), J2="1/2"), "open"),
            (kw.models.ShastrySutherland(L=4, J="4/5", sz=5), "dimers"),
        ):
            with self.subTest(rule):
                plain = problem.hamiltonian(backend="netket")
                signed = problem.hamiltonian(backend="netket", sign_rule=True)
                a, b = plain.to_dense(), signed.to_dense()
                np.testing.assert_allclose(np.linalg.eigvalsh(a), np.linalg.eigvalsh(b), atol=1e-10)
                match = kw.identify(signed, problems=[problem])
                self.assertFalse(match.exact)
                self.assertAlmostEqual(match.scale, 1)
                self.assertAlmostEqual(match.shift, 0)
        # Only the nearest-neighbor model has no positive matrix element left.
        chain = kw.models.Heisenberg(L=8, lattice="chain")
        dense = chain.hamiltonian(backend="netket", sign_rule=True).to_dense()
        self.assertLessEqual((dense - np.diag(np.diag(dense))).max(), 0)
        for problem in (
            kw.models.Heisenberg(L=3, lattice="triangular", sz="1/2"),
            kw.models.Heisenberg(L=5, lattice="chain", sz="1/2"),
            kw.models.Hubbard(L=4, U=8, n_up=2, n_down=2),
        ):
            with self.assertRaisesRegex(ValueError, "sign rule"):
                problem.hamiltonian(backend="netket", sign_rule=True)
        with self.assertRaisesRegex(ValueError, "netket"):
            chain.hamiltonian(sign_rule=True)

    def test_examples_of_the_documentation(self):
        """Run every Python block of the page in order, as a reader would."""
        root = Path(__file__).resolve().parents[1]
        home = (root / "site/index.html").read_text()
        (example,) = re.findall(r"<code>(import ketworks.*?)</code>", home, re.S)
        names = {}
        exec(example, names)
        self.assertTrue(names["kw"].identify(names["H"]).exact)
        page = root / "pages/python.md"
        names, results = {}, []
        for block in re.findall(r"^```python\n(.*?)^```$", page.read_text(), re.M | re.S):
            if ".energies()" in block:
                continue  # Needs the site data, see test_energies.py
            with redirect_stdout(StringIO()) as printed, redirect_stderr(StringIO()):
                exec(compile(block, str(page), "exec"), names)
            results.append((block, dict(names), printed.getvalue()))
        (trained,) = [n for block, n, _ in results if "driver.run" in block]
        self.assertEqual(trained["problem"].id, "KW-0126")
        # Exact ground-state energy per site of the 16-spin chain
        self.assertLess(abs(trained["per_site"] + 0.4463935), 1e-3)
        self.assertLess(trained["error"], 2e-4)
        (kagome,) = [n for block, n, _ in results if "nk.graph.Kagome" in block]
        self.assertEqual((kagome["match"].id, kagome["match"].exact), ("KW-0146", False))
        self.assertAlmostEqual(kagome["match"].scale, 4)
        (block, printed), = [(b, out) for b, _, out in results if "kw.nearest" in b]
        self.assertEqual(printed.split("\n")[:-1], re.findall(r"^# (.*)$", block, re.M))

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
        self.assertEqual(kw.identify(op).problem, problem)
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

    def test_local_cutoff_changes_action(self):
        # Same stored terms, but the next-nearest-neighbor flips are suppressed.
        problem = kw.models.J1J2(L=3, J2=0.5, sz=0.5)
        op = problem.hamiltonian(backend="netket")
        altered = nk.operator.LocalOperator(
            op.hilbert, list(op.operators), list(op.acting_on), mel_cutoff=0.3
        )
        self.assertFalse(np.array_equal(op.to_dense(), altered.to_dense()))
        for candidate in (altered, altered.to_numba_operator()):
            with self.assertRaisesRegex(ValueError, "cutoff"):
                problem.check_hamiltonian(candidate)
            with self.assertRaisesRegex(ValueError, "cutoff"):
                kw.identify(candidate, [problem])

    def test_kw0001_cutoff_is_rejected(self):
        problem = kw.benchmark("KW-0001")
        op = problem.hamiltonian(backend="netket")
        altered = nk.operator.LocalOperator(
            op.hilbert, list(op.operators), list(op.acting_on), mel_cutoff=0.3
        )
        with self.assertRaisesRegex(ValueError, "cutoff"):
            problem.check_hamiltonian(altered)
        with self.assertRaisesRegex(ValueError, "cutoff"):
            kw.identify(altered)

    def test_imaginary_constant_is_never_an_energy_shift(self):
        problem = kw.benchmark("KW-0004")
        op = problem.hamiltonian(backend="netket")
        for shift in (1j, 1e-12j, 2 + 1j):
            altered = nk.operator.LocalOperator(
                op.hilbert, list(op.operators), list(op.acting_on),
                constant=shift, dtype=complex, mel_cutoff=0.0,
            )
            with self.assertRaises(ValueError):
                problem.check_hamiltonian(altered)
            with self.assertRaises(ValueError):
                kw.identify(altered)

    def test_small_coupling_change_is_only_a_numerical_match(self):
        problem = kw.benchmark("KW-0001")
        other = problem.replace(J2=0.5000000001).hamiltonian(backend="netket")
        match = kw.identify(other)
        self.assertEqual(match.id, problem.id)
        self.assertFalse(match.exact)
        with self.assertRaises(ValueError):
            problem.check_hamiltonian(other)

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
