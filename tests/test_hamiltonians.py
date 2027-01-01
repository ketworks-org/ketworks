"""Ketboard public identifiers, conventions and per-instance downloads."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, product
import json
from pathlib import Path
import re
import tempfile
import unittest

import ketworks as kw
from nqsbot.build import build
from nqsbot.check_revisions import check_ids
from nqsbot.hamiltonians import definitions, problem_of, fingerprint, source_fingerprint
from nqsbot.schema import ROOT, benchmarks


class HamiltonianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = benchmarks()
        cls.entries = json.loads((ROOT / "ketworks/hamiltonians.json").read_text())

    def test_documentation_covers_the_public_interface(self):
        page = (ROOT / "pages/python.md").read_text()
        names = [f"kw.{n}(" for n in kw.__all__ if n != "models"]
        names += [f"`kw.models.{n}`" for n in (*kw.models.MODELS, "Heisenberg")]
        self.assertEqual([n for n in names if n not in page], [])

    def test_reference_operators(self):
        # Determine each pair by minimum-image distance, independently of the generator.
        expected = {
            "KW-0001": ("j1j2-square-10x10-pbc-j2-0p5-sz0", 10, [50], 400),
            "KW-0002": ("hubbard-square-16x16-pbc-u8-n224-sz0", 16, [112, 112], 512),
            "KW-0003": ("heisenberg-square-10x10-pbc-sz0", 10, [50], 200),
            "KW-0004": ("heisenberg-square-6x6-pbc-sz0", 6, [18], 72),
            "KW-0005": ("heisenberg-square-6x6-obc-sz0", 6, [18], 60),
            "KW-0006": ("hubbard-square-8x8-pbc-u8-n56-sz0", 8, [28, 28], 128),
        }
        docs = definitions(ROOT, self.registry)
        for code, (key, length, counts, size) in expected.items():
            with self.subTest(code=code):
                doc = docs[key]
                self.assertEqual(doc["short_id"], code)
                bonds = []
                for a, b in combinations(range(length ** 2), 2):
                    dx = abs(a % length - b % length)
                    dy = abs(a // length - b // length)
                    if code != "KW-0005":
                        dx, dy = min(dx, length - dx), min(dy, length - dy)
                    if dx + dy == 1:
                        bonds.append([a, b, 1])
                    elif code == "KW-0001" and dx == dy == 1:
                        bonds.append([a, b, "1/2"])
                self.assertEqual(len(bonds), size)
                operator = dict(kind="spin", counts=counts, sites=length ** 2, bonds=sorted(bonds))
                if len(counts) == 2:
                    operator.update(kind="hubbard", U=8)
                self.assertEqual(doc["operator"], operator)
                self.assertEqual(doc["constant_shift"], 0)
                self.assertEqual(doc["energy_per"], "site")

    def test_every_bond_has_the_right_length(self):
        # Rebuild positions from the documented site order and measure each bond with the
        # minimum image. Distinct bonds of the right length in the right number are complete.
        root3 = 3 ** 0.5
        hexagonal = [(1, 0), (0.5, root3 / 2)]
        lattices = {  # Primitive vectors, sites of a cell, neighbors and squared length per shell
            "Chain": ([(1,)], [(0,)], [(2, 1), (2, 4)]),
            "Square": ([(1, 0), (0, 1)], [(0, 0)], [(4, 1), (4, 2)]),
            "Triangular": (hexagonal, [(0, 0)], [(6, 1), (6, 3)]),
            "Honeycomb": (hexagonal, [(0, 0), (0.5, root3 / 6)], [(3, 1 / 3), (6, 1)]),
            "Kagome": (hexagonal, [(0, 0), (0.5, 0), (0.25, root3 / 4)], [(4, 0.25)]),
            "Pyrochlore": ([(1, 1, 0), (0, 1, 1), (1, 0, 1)],
                           [(0, 0, 0), (0.5, 0.5, 0), (0, 0.5, 0.5), (0.5, 0, 0.5)], [(6, 0.5)]),
        }
        docs = definitions(ROOT, self.registry)
        self.assertEqual(len(docs), len(self.entries))
        for key, doc in docs.items():
            with self.subTest(key=key):
                row, problem, operator = self.registry[key], doc["problem"], doc["operator"]
                vectors, basis, shells = lattices[row["part"]]
                dim, n = len(vectors), row["sites"]
                self.assertEqual(operator["sites"], n)
                L = problem["L"] if isinstance(problem["L"], list) else [problem["L"]] * dim
                periods = L if isinstance(L[0], list) else [[x * (i == k) for i in range(dim)] for k, x in enumerate(L)]
                pbc = problem["pbc"] if isinstance(problem["pbc"], list) else [problem["pbc"]] * dim

                def position(i):
                    i, s = divmod(i, len(basis))
                    cell = []
                    for k in range(dim):
                        i, x = divmod(i, periods[k][k])
                        cell.append(x)
                    return [sum(c * v[d] for c, v in zip(cell, vectors)) + basis[s][d] for d in range(dim)]

                images = [[sum(m[k] * periods[k][j] * vectors[j][d] for k in range(dim) for j in range(dim))
                           for d in range(dim)] for m in product((-1, 0, 1), repeat=dim)
                          if all(pbc[k] or not m[k] for k in range(dim))]
                points = [position(i) for i in range(n)]
                found = Counter()
                for i, j, weight in operator["bonds"]:
                    self.assertLess(i, j)
                    delta = [x - y for x, y in zip(points[i], points[j])]
                    length = sum(x * x for x in delta)
                    if length > shells[-1][1] + 1e-9:
                        length = min(sum((x + y) ** 2 for x, y in zip(delta, m)) for m in images)
                    shell = [k for k, (_, d) in enumerate(shells) if abs(d - length) < 1e-9]
                    self.assertEqual(len(shell), 1)
                    # Hopping changes sign exactly where it leaves the cell along y.
                    crosses = pbc[-1] == "anti" and abs(delta[-1]) > periods[-1][-1] / 2
                    found[shell[0], abs(Fraction(weight)), (Fraction(weight) < 0) != crosses] += 1
                self.assertEqual(len({(i, j) for i, j, _ in operator["bonds"]}), sum(found.values()))
                per_shell = [sum(v for k, v in found.items() if k[0] == s) for s in range(2)]
                if all(pbc):
                    expected = [z * n // 2 for z, _ in shells]
                elif row["part"] == "Chain":
                    expected = [n - 1, n - 2]
                elif pbc == [True, False]:
                    expected = [n + L[0] * (L[1] - 1), 0]
                else:
                    diagonal = (L[0] - 1) * (L[1] - 1)
                    near = L[0] * (L[1] - 1) + L[1] * (L[0] - 1)
                    expected = [near, 2 * diagonal] if row["part"] == "Square" else [near + diagonal, 0]
                self.assertEqual(per_shell[0], expected[0])
                if row["family"] == "Shastry–Sutherland":
                    self.assertEqual(per_shell[1], n // 2)
                    dimers = [i for *bond, w in operator["bonds"] if w == 1 for i in bond]
                    self.assertEqual(sorted(dimers), list(range(n)))
                    first = [b for b in operator["bonds"] if b[2] == 1][0]
                    self.assertEqual(first, [0, L[0] + 1, 1])
                elif problem.get("J2") or problem.get("tp"):
                    self.assertEqual(per_shell[1], expected[1])
                else:
                    self.assertEqual(per_shell[1], 0)
                self.assertLessEqual(len(found), 2)

    def test_couplings_match_the_benchmark_key(self):
        # Keys were written before this catalogue and spell the couplings independently.
        docs = definitions(ROOT, self.registry)
        names = {"j2": "J2", "tp": "tp", "u": "U", "v": "V", "h": "h"}
        for key, doc in docs.items():
            with self.subTest(key=key):
                problem, stated = doc["problem"], {}
                for part, value in re.findall(r"-(j2|tp|u|v|h)-?(-?[\dp]+)(?=-|$)", key.replace("tp-", "tp--")):
                    stated[names[part]] = float(value.replace("p", "."))
                if key.startswith("hubbard") and "-u-" in key:
                    stated["U"] = -abs(stated["U"])
                for name in set(names.values()) & set(problem):
                    self.assertAlmostEqual(float(Fraction(problem[name])), stated.get(name, 0), places=4)
                counts, n = doc["operator"].get("counts"), re.search(r"-n(\d+)", key)
                if n:
                    self.assertEqual(sum(counts), int(n[1]))
                sz = re.search(r"-sz([\dp]+)", key)
                if sz and "n_up" not in problem:
                    self.assertEqual(counts[0] - doc["operator"]["sites"] / 2, float(sz[1].replace("p", ".")))

    def test_page_text_must_state_the_whole_problem(self):
        rows = self.registry
        for key, field, old, new in (
            ("hubbard-square-8x8-pbc-u8-n56-sz0", "hamiltonian", "tprime = 0", "tprime = -0.2"),
            ("tfim-square-8x8-obc-h3", "hamiltonian", "no constant shift", "constant shift 1"),
            ("tv-square-4x4-pbc-v1-n5", "geometry", "(no twist)", "(twisted)"),
            ("heisenberg-kagome-4x4-pbc-sz0", "geometry", "periodic along 4 a1", "periodic along 5 a1"),
            ("hubbard-square-16x16-pa-u8-n214-sz0", "geometry", "antiperiodic along y (", "open along y ("),
            ("bosehubbard-square-8x8-pbc-u17-n64", "hamiltonian", "no truncation", "truncation"),
            ("shastry-sutherland-square-6x6-pbc-j0p8-sz0", "geometry", "both even", "both odd"),
            ("j1j2-square-10x10-pbc-j2-0p5-sz0", "sites", None, 99),
            ("j1j2-square-10x10-pbc-j2-0p5-sz0", "part", None, "Kagome"),
        ):
            row = dict(rows[key], **{field: rows[key][field].replace(old, new) if old else new})
            with self.subTest(key=key, field=field), self.assertRaises(ValueError):
                self.assertNotEqual(row, rows[key])
                problem_of(row)
        for family in ("Holstein", "Kondo–Heisenberg", "Z₂ lattice gauge theory", "SU(2) lattice gauge theory"):
            row = next(r for r in rows.values() if r["family"] == family)
            with self.assertRaisesRegex(ValueError, "unsupported model"):
                problem_of(row)

    def test_every_supported_instance_has_an_id(self):
        keys = {e["benchmark_id"] for e in self.entries}
        for row in self.registry.values():
            if row["category"].startswith("lattice") and row["id"] not in keys:
                with self.subTest(key=row["id"]), self.assertRaisesRegex(ValueError, "unsupported"):
                    problem_of(row)

    def test_clusters(self):
        models = kw.models
        self.assertEqual(models.Heisenberg(L=(8, 8)), models.Heisenberg(L=8))
        self.assertEqual(models.Heisenberg(L=8, pbc=(True, True)), models.Heisenberg(L=8))
        self.assertEqual(models.Heisenberg(L=((8, 0), (0, 4))), models.Heisenberg(L=(8, 4)))
        tilted = models.Heisenberg(L=((4, 4), (4, -4)))
        self.assertEqual(tilted, models.Heisenberg(L=[[8, 0], [4, 4]]))
        self.assertEqual(tilted.sites, 32)
        for bad in (dict(L=2), dict(L=(4, 2)), dict(L=(4, 4, 4)), dict(L=((4, 4), (8, 8))), dict(L=0),
                    dict(L=8, pbc="anti"), dict(L=8, pbc=(True, 1)), dict(L=8, lattice="cubic"),
                    dict(L=((4, 4), (4, -4)), pbc=False)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                models.Heisenberg(**bad)
        with self.assertRaises(ValueError):
            models.J1J2(L=6, lattice="kagome", J2=0.5)
        for bad in (dict(L=5), dict(L=6, pbc=False), dict(L=6, lattice="triangular")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                models.ShastrySutherland(J=0.8, **bad)

    def test_distance_between_definitions(self):
        J1J2, Hubbard = kw.models.J1J2, kw.models.Hubbard
        a, b = J1J2(L=4, J2=0.5), J1J2(L=4, J2=0.6)
        self.assertEqual(kw.distance(a, a.spec()), 0)
        # 32 bonds with three Pauli strings each, whose coefficients differ by 0.1/4.
        self.assertAlmostEqual(kw.distance(a, b), (96 * 0.025 ** 2) ** 0.5)
        self.assertAlmostEqual(kw.distance(a, b), kw.distance(b, a))
        self.assertEqual(kw.identify(b, [a, b]).problem, b)
        with self.assertRaisesRegex(ValueError, "sectors"):
            kw.distance(a, a.replace(sz=1))
        u = Hubbard(L=3, U=4, n_up=2, n_down=1)
        # n_up n_down = (1 - Z_up)(1 - Z_down)/4. The part linear in Z is constant in the sector.
        fluctuation, constant = 9 / 16, 9 / 4 - (9 - 4) / 4 - (9 - 2) / 4
        self.assertAlmostEqual(kw.distance(u, u.replace(U=5)), (fluctuation + constant ** 2) ** 0.5)
        with self.assertRaises(ValueError):
            kw.identify(a.replace(J2="0.123"))

    def test_every_benchmark_identifies_as_itself(self):
        for problem in [kw.benchmark(e["short_id"]) for e in self.entries]:
            with self.subTest(code=problem.id):
                match = kw.identify(problem)
                self.assertEqual(match.id, problem.id)
                self.assertTrue(match.exact)
                self.assertEqual(match.energy(-1.5), -1.5)
                self.assertEqual(match.energy_per_site(-1.5), -1.5 / problem.sites)

    def test_nearest(self):
        custom = kw.models.J1J2(L=10, J2=0.52)
        found = kw.nearest(custom)
        self.assertEqual([x.problem.J2 for x in found], [Fraction(1, 2), Fraction(11, 20), Fraction(9, 20)])
        # Equal numbers of J1 and J2 bonds, so the norm is proportional to sqrt(J1² + J2²).
        # The best unit turns the distance into the sine of the angle between the couplings.
        for problem, distance, scale in found:
            J2 = float(problem.J2)
            self.assertAlmostEqual(distance, abs(J2 - 0.52) / ((1 + 0.52 ** 2) * (1 + J2 ** 2)) ** 0.5)
            self.assertAlmostEqual(scale, (1 + 0.52 * J2) / (1 + J2 ** 2))
        self.assertEqual(kw.nearest(custom.spec()), found)
        exact = kw.nearest(kw.benchmark("KW-0001"), n=1)
        self.assertEqual(exact, [(kw.benchmark("KW-0001"), 0, 1)])
        # An attractive interaction points away from a repulsive one, but the hopping remains.
        self.assertTrue(all(0 <= x.distance <= 1 for x in kw.nearest(kw.benchmark("KW-0108"), n=100)))
        # The constant from U would put t' = 0 and t' = -0.3 almost at the same distance.
        hubbard = kw.nearest(kw.models.Hubbard(L=8, U=7, n_up=28, n_down=28), n=100)
        self.assertEqual(hubbard[0].problem.id, "KW-0006")
        tilted = next(x for x in hubbard if x.problem.tp and x.problem.U == 8)
        self.assertGreater(tilted.distance, 1.2 * hubbard[0].distance)
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                kw.nearest(custom, n=bad)
        with self.assertRaisesRegex(ValueError, "No benchmark has this Hilbert space"):
            kw.nearest(kw.models.J1J2(L=11, J2=0.5, sz="1/2"))

    def test_reject_drift_and_ambiguous_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ketworks").mkdir()
            path = root / "ketworks/hamiltonians.json"
            path.write_text(json.dumps(self.entries))
            key = self.entries[0]["benchmark_id"]
            for field in ("sector", "geometry", "unit", "hamiltonian", "instance_label"):
                changed = {**self.registry, key: dict(self.registry[key], **{field: "changed"})}
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "entry changed"):
                    definitions(root, changed)
            for field in ("wiki", "category", "name", "description"):
                changed = {**self.registry, key: dict(self.registry[key], **{field: "changed"})}
                with self.subTest(field=field):
                    self.assertEqual(definitions(root, changed), definitions(root, self.registry))
            for field, value in (("L", 9), ("pbc", False), ("pbc", "anti"), ("sz", 1), ("lattice", "kagome"),
                                 ("J2", "1/3"), ("J2", 0.5), ("J2", "2/4"), ("sz", False), ("shift", -1),
                                 ("model", "Hubbard"), ("model", "Unknown")):
                copy = deepcopy(self.entries)
                copy[0]["problem"][field] = value
                path.write_text(json.dumps(copy))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    definitions(root, self.registry)
            for field, value in (("short_id", "../file"), ("short_id", "KW-0002"),
                                 ("benchmark_id", "unknown"), ("operator_sha256", "0" * 64)):
                copy = deepcopy(self.entries)
                copy[0][field] = value
                path.write_text(json.dumps(copy))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    definitions(root, self.registry)

    def test_published_ids_cannot_be_reassigned(self):
        entry = self.entries[0]
        check_ids([entry], [dict(entry, source_sha256="new text"), *self.entries[1:]])
        for changed in ([], [dict(entry, short_id="KW-3333")], [dict(entry, benchmark_id="other")],
                        [dict(entry, operator_sha256="0" * 64)]):
            with self.assertRaisesRegex(ValueError, "cannot remove or reassign"):
                check_ids([entry], changed)

    def test_build_adds_only_short_ids_to_benchmark_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "site").mkdir()
            (root / "ketworks").mkdir()
            for filename in ("data/benchmarks.json", "ketworks/hamiltonians.json"):
                (root / filename).write_bytes((ROOT / filename).read_bytes())
            payload = build(root)
            ids = {e["benchmark_id"]: e["short_id"] for e in self.entries}
            for row in payload["benchmarks"]:
                key = row["id"]
                self.assertEqual(row.get("short_id"), ids.get(key))
                if key in ids:
                    path = root / "dist/hamiltonians" / (ids[key] + ".json")
                    doc = json.loads(path.read_text())
                    self.assertEqual(doc["schema_version"], 2)
                    self.assertEqual(doc["benchmark_id"], key)
                    self.assertEqual(doc["operator_sha256"], fingerprint(doc["operator"]))
                    self.assertEqual(doc["source_sha256"], source_fingerprint(self.registry[key]))
                    self.assertNotIn("operator", row)
                    problem = kw.load(path)
                    self.assertEqual(problem, kw.benchmark(ids[key]))
                    self.assertEqual(problem.hamiltonian(), doc["operator"])
                    self.assertEqual(kw.identify(doc["operator"]).problem, problem)
                    # Wording on the site may move on after the package is installed.
                    path.write_text(json.dumps(dict(doc, source_sha256="0" * 64)))
                    self.assertEqual(kw.load(path), problem)
                    path.write_text(json.dumps(dict(doc, convention="other")))
                    with self.assertRaises(ValueError):
                        kw.load(path)
                    doc["operator"]["bonds"][0][2] = -1
                    doc["operator_sha256"] = fingerprint(doc["operator"])
                    path.write_text(json.dumps(doc))
                    with self.assertRaises(ValueError):
                        kw.load(path)

    def test_legacy_square_downloads(self):
        from ketworks.catalogue import document

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "operator.json"
            for entry in self.entries[:6]:
                problem = kw.benchmark(entry["short_id"])
                old = document(entry, problem)
                old["schema_version"] = 1
                path.write_text(json.dumps(old))
                self.assertEqual(kw.load(path), problem)  # expanded preview
                del old["problem"]
                old["site_order"] = "i = x + length*y, zero-based"
                square = dict(length=problem.L, boundary="periodic" if problem.pbc else "open")
                if isinstance(problem, kw.models.Hubbard):
                    square.update(t=1, U=8, n_up=problem.n_up, n_down=problem.n_down)
                else:
                    square.update(J1=1, J2="1/2" if problem.J2 else 0, n_up=problem.sites // 2)
                old["square"] = square
                path.write_text(json.dumps(old))
                self.assertEqual(kw.load(path), problem)
                for changes in (
                    dict(schema_version=2), dict(schema_version=3), dict(site_order="reversed"),
                    dict(square=dict(square, n_up=1)), dict(problem=problem.describe()),
                    dict(operator=dict(old["operator"], sites=123)), dict(constant_shift=1),
                ):
                    with self.subTest(code=problem.id, fields=changes.keys()):
                        path.write_text(json.dumps(dict(old, **changes)))
                        with self.assertRaises(ValueError):
                            kw.load(path)

    def test_discovery_is_not_strict_equality(self):
        problem = kw.benchmark("KW-0001")
        # The second rational even rounds to exactly 1 in binary64.
        for w in ("1000000001/1000000000", "1000000000000000001/1000000000000000000"):
            spec = problem.spec()
            self.assertEqual(spec["bonds"][0][2], 1)
            spec["bonds"][0][2] = w
            match = kw.identify(spec)
            self.assertEqual(match.problem, problem)
            self.assertFalse(match.exact)
            with self.assertRaises(ValueError):
                problem.check_hamiltonian(spec)
        nearby = problem.replace(J2="5000000000000000001/10000000000000000000")
        self.assertFalse(kw.identify(nearby).exact)
        self.assertEqual(kw.identify(nearby, [problem, nearby]).problem, nearby)
        with self.assertRaises(ValueError):
            problem.check_hamiltonian(nearby)
        for extra in (dict(constant_shift=17), dict(U=8), dict(counts=[True])):
            with self.assertRaises(ValueError):
                kw.identify(dict(problem.spec(), **extra))

    def test_default_is_an_independent_exact_dictionary(self):
        problem = kw.benchmark("KW-0001")
        spec = problem.hamiltonian()
        self.assertEqual(spec, problem.hamiltonian(backend="spec"))
        self.assertEqual(spec, json.loads(json.dumps(problem.spec())))
        problem.check_hamiltonian(spec)
        spec["bonds"][0][2] = True  # Python treats True and 1 as equal.
        with self.assertRaises(ValueError):
            problem.check_hamiltonian(spec)
        self.assertEqual(kw.identify(problem.hamiltonian()).problem, problem)
        custom = problem.replace(J2="1/3")
        self.assertIn([0, 11, "1/3"], custom.hamiltonian()["bonds"])
        custom.check_hamiltonian(custom.hamiltonian())
        with self.assertRaises(ValueError):
            kw.identify(custom.hamiltonian())

    def test_explicit_backend_required_for_hilbert(self):
        problem = kw.benchmark("KW-0002")
        with self.assertRaisesRegex(ValueError, "hilbert and sign_rule require"):
            problem.hamiltonian(hilbert=object())
        with self.assertRaisesRegex(ValueError, "backend"):
            problem.hamiltonian(backend="typo")

    def test_change_parameters_resolves_the_new_identity(self):
        initial = kw.benchmark("KW-0001")
        self.assertEqual(initial, kw.models.J1J2(L=10, J2=0.5))
        other = initial.replace(L=20, J2=0.45)
        self.assertIsNone(other.id)
        self.assertIn([0, 21, "9/20"], other.spec()["bonds"])
        self.assertEqual(other.replace(L=10, J2="1/2").id, initial.id)
        self.assertEqual(initial.replace(J2=0).id, "KW-0003")
        self.assertEqual(kw.benchmark("KW-0004").replace(pbc=False).id, "KW-0005")
        self.assertIsNone(initial.replace(sz=1).id)
        self.assertEqual(kw.models.Hubbard(L=8, n_up=28, n_down=28, U=8).id, "KW-0006")
        for change in (dict(L=2), dict(L=3), dict(pbc=1), dict(sz=True),
                       dict(J2=float("nan")), dict(J2="1/0")):
            with self.assertRaises(ValueError):
                initial.replace(**change)
        with self.assertRaises(ValueError):
            kw.benchmark("KW-0002").replace(n_up=-1)
        with self.assertRaises(ValueError):
            kw.benchmark("KW-999999")

    def test_reject_values_that_are_not_real_numbers(self):
        for bad in (True, None, 1j, [1]):
            with self.assertRaises(ValueError):
                kw.models.J1J2(L=10, J2=bad)
            with self.assertRaises(ValueError):
                kw.models.Hubbard(L=8, U=8, n_up=bad, n_down=28)
