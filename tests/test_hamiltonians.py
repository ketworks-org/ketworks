"""Ketboard public identifiers, conventions and per-instance downloads."""

from copy import deepcopy
from fractions import Fraction
from itertools import combinations
import json
from pathlib import Path
import re
import tempfile
import unittest

import ketworks as kw
from nqsbot.build import build
from nqsbot.check_revisions import check_ids
from nqsbot.hamiltonians import checked_model, definitions, fingerprint, source_fingerprint
from nqsbot.schema import ROOT, benchmarks


class HamiltonianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = benchmarks()
        cls.entries = json.loads((ROOT / "ketworks/hamiltonians.json").read_text())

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

    def test_every_operator_matches_its_benchmark_key(self):
        # Read the parameters from the key and count valid, distinct bonds. Neither the
        # generator nor the parameters stored in the mapping enter the expectation.
        docs = definitions(ROOT, self.registry)
        self.assertEqual(len(docs), len(self.entries))
        for key, doc in docs.items():
            with self.subTest(key=key):
                m = re.fullmatch(r"(heisenberg|j1j2|hubbard)-square-(\d+)x\2-(pbc|obc)"
                                 r"(?:-j2-([\dp]+))?(?:-u(-?[\dp]+)-n(\d+))?-sz0", key)
                model, length, periodic = m[1], int(m[2]), m[3] == "pbc"
                operator, n = doc["operator"], length ** 2
                self.assertEqual(operator["sites"], n)
                if model == "hubbard":
                    self.assertEqual(operator["counts"], [int(m[6]) // 2] * 2)
                    grid = re.search(r"10\^\((-?\d+)/(\d+)\)", self.registry[key]["hamiltonian"])
                    if grid:  # The key shortens a coupling of a logarithmic grid.
                        value = 10 ** (int(grid[1]) / int(grid[2]))
                        self.assertAlmostEqual(float(Fraction(operator["U"])), value, places=9)
                        self.assertAlmostEqual(value, float(m[5].replace("p", ".")), places=4)
                    else:
                        self.assertEqual(Fraction(operator["U"]), Fraction(m[5].replace("p", ".")))
                else:
                    self.assertEqual(operator["counts"], [n // 2])
                    self.assertNotIn("U", operator)
                near = diagonal = 0
                for a, b, weight in operator["bonds"]:
                    dx, dy = abs(a % length - b % length), abs(a // length - b // length)
                    if periodic:
                        dx, dy = min(dx, length - dx), min(dy, length - dy)
                    self.assertLess(a, b)
                    if dx + dy == 1:
                        near += 1
                        self.assertEqual(weight, 1)
                    else:
                        diagonal += 1
                        self.assertEqual((dx, dy), (1, 1))
                        self.assertEqual(Fraction(weight), Fraction(m[4].replace("p", ".")))
                self.assertEqual(len({(a, b) for a, b, _ in operator["bonds"]}), near + diagonal)
                self.assertEqual(near, 2 * n if periodic else 2 * length * (length - 1))
                expected = 2 * n if periodic else 2 * (length - 1) ** 2
                self.assertEqual(diagonal, expected if model == "j1j2" else 0)

    def test_coupling_must_match_the_page(self):
        by_key = {e["benchmark_id"]: e["square"] for e in self.entries}
        for key, field, value in (("j1j2-square-10x10-pbc-j2-0p5-sz0", "J2", "11/20"),
                                  ("hubbard-square-8x8-pbc-u8-n56-sz0", "U", 7),
                                  ("hubbard-square-8x8-pbc-u-8-n56-sz0", "U", 8),
                                  ("hubbard-square-4x4-pbc-u3p59381-n8-sz0", "U", "18/5")):
            row, square = self.registry[key], by_key[key]
            checked_model(row, square)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "coupling differs"):
                checked_model(row, {**square, field: value})
        row = dict(row, hamiltonian=row["hamiltonian"].replace("tprime = 0", "tprime = -0.2"))
        with self.assertRaisesRegex(ValueError, "unsupported Hamiltonian text"):
            checked_model(row, square)
        self.assertEqual(kw.models.Hubbard(L=4, U=3.593813664, n_up=4, n_down=4).id,
                         next(e["short_id"] for e in self.entries
                              if e["benchmark_id"] == "hubbard-square-4x4-pbc-u3p59381-n8-sz0"))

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
            for field, value in (("length", 9), ("boundary", "open"), ("n_up", 49),
                                 ("J2", "1/3"), ("J2", 0.5), ("J1", True), ("shift", -1)):
                copy = deepcopy(self.entries)
                copy[0]["square"][field] = value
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
                    self.assertEqual(doc["benchmark_id"], key)
                    self.assertEqual(doc["operator_sha256"], fingerprint(doc["operator"]))
                    self.assertEqual(doc["source_sha256"], source_fingerprint(self.registry[key]))
                    self.assertNotIn("operator", row)
                    problem = kw.load(path)
                    self.assertEqual(problem, kw.benchmark(ids[key]))
                    self.assertEqual(problem.hamiltonian(), doc["operator"])
                    self.assertEqual(kw.identify(doc["operator"]), problem)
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

    def test_default_is_an_independent_exact_dictionary(self):
        problem = kw.benchmark("KW-0001")
        spec = problem.hamiltonian()
        self.assertEqual(spec, problem.hamiltonian(backend="spec"))
        self.assertEqual(spec, json.loads(json.dumps(problem.spec())))
        problem.check_hamiltonian(spec)
        spec["bonds"][0][2] = True  # Python treats True and 1 as equal.
        with self.assertRaises(ValueError):
            problem.check_hamiltonian(spec)
        with self.assertRaises(ValueError):
            kw.identify(spec)
        self.assertEqual(kw.identify(problem.hamiltonian()), problem)
        custom = problem.replace(J2="1/3")
        self.assertIn([0, 11, "1/3"], custom.hamiltonian()["bonds"])
        custom.check_hamiltonian(custom.hamiltonian())
        with self.assertRaises(ValueError):
            kw.identify(custom.hamiltonian())

    def test_explicit_backend_required_for_hilbert(self):
        problem = kw.benchmark("KW-0002")
        with self.assertRaisesRegex(ValueError, "hilbert requires"):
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
