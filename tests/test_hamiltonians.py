"""Ketboard public identifiers, conventions and per-instance downloads."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from nqsbot.build import build
from nqsbot.check_revisions import check_ids
from nqsbot.hamiltonians import definitions, fingerprint
from nqsbot.schema import ROOT, benchmarks


class HamiltonianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = benchmarks()
        cls.entries = json.loads((ROOT / "data/hamiltonians.json").read_text())

    def test_reference_operators(self):
        # Construct the expected edges independently by translations on the lattice.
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
                shifts = [(1, 0, 1), (0, 1, 1)]
                if code == "KW-0001":
                    shifts += [(1, 1, "1/2"), (1, -1, "1/2")]
                bonds = []
                for a in range(length ** 2):
                    for dx, dy, weight in shifts:
                        x, y = a % length + dx, a // length + dy
                        if code == "KW-0005" and (x >= length or y >= length):
                            continue
                        b = x % length + length * (y % length)
                        bonds.append([min(a, b), max(a, b), weight])
                self.assertEqual(len(bonds), size)
                operator = dict(kind="spin", counts=counts, sites=length ** 2, bonds=sorted(bonds))
                if len(counts) == 2:
                    operator.update(kind="hubbard", U=8)
                self.assertEqual(doc["operator"], operator)
                self.assertEqual(doc["constant_shift"], 0)
                self.assertEqual(doc["energy_per"], "site")

    def test_reject_drift_and_ambiguous_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            path = root / "data/hamiltonians.json"
            path.write_text(json.dumps(self.entries))
            key = self.entries[0]["benchmark_id"]
            for field in ("sector", "geometry", "unit", "hamiltonian", "instance_label"):
                changed = {**self.registry, key: dict(self.registry[key], **{field: "changed"})}
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "entry changed"):
                    definitions(root, changed)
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
            for filename in ("benchmarks.json", "hamiltonians.json"):
                (root / "data" / filename).write_bytes((ROOT / "data" / filename).read_bytes())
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
                    self.assertEqual(doc["source_sha256"], fingerprint(self.registry[key]))
                    self.assertNotIn("operator", row)
