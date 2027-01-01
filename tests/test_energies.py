"""Energies published for the package, and how the package and its command line read them."""
from contextlib import redirect_stdout
from decimal import Decimal
from io import BytesIO, StringIO
import json
import os
import re
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import ketworks as kw
from ketworks.__main__ import main
from nqsbot.energies import instance_files, with_error
from nqsbot.schema import ROOT, benchmarks


class EnergyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = benchmarks()
        cls.ids = {e["benchmark_id"]: e["short_id"] for e in json.loads((ROOT / "ketworks/hamiltonians.json").read_text())}
        cls.files = instance_files(ROOT, {k: {**b, "short_id": cls.ids.get(k)} for k, b in cls.registry.items()})

    def site(self, request, timeout):
        """The published files without a server."""
        name = re.fullmatch(r"https://ketworks\.org/energies/(.+)\.json", request.full_url)[1]
        if name not in self.files:
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)
        return BytesIO(json.dumps(self.files[name]).encode())

    def setUp(self):
        mock = patch("ketworks.board.urlopen", self.site)
        mock.start()
        self.addCleanup(mock.stop)

    def run_command(self, *arguments):
        with redirect_stdout(StringIO()) as out:
            main(arguments)
        return out.getvalue()

    def test_every_recorded_energy_is_published_once(self):
        results = [r for p in (ROOT / "data/results").glob("*.json") for r in json.loads(p.read_text())["results"]]
        references = [r for p in (ROOT / "data/references").glob("*.json") for r in json.loads(p.read_text())["references"]]
        rows = [r for key in self.registry for r in self.files[key]["energies"]]
        self.assertEqual(sum(r["kind"] == "neural" for r in rows), len(results))
        self.assertEqual(sum(r["kind"] != "neural" for r in rows), len(references))
        self.assertEqual(sorted(r["printed"] for r in rows), sorted(r["energy_token"] for r in results + references))
        for key, code in self.ids.items():
            self.assertIs(self.files[code], self.files[key])
        for document in self.files.values():
            values = [Decimal(r["energy"]) for r in document["energies"]]
            self.assertEqual(values, sorted(values))

    def test_error_bars_are_written_as_on_ketboard(self):
        for arguments, text in ((("-0.49755", "0.00001"), "-0.49755(1)"), (("-0.515967", "0.000056"), "-0.515967(56)"), (("-0.5", None), "-0.5"),
                                (("-0.6708", "0.0001", True), "-0.6708 ± <0.0001"), (("-0.5", "0.01"), "-0.5 ± 0.01"), (("-12", "3"), "-12(3)")):
            self.assertEqual(with_error(*arguments), text)

    def test_energies_of_a_problem(self):
        problem = kw.benchmark("KW-0001")
        found = problem.energies()
        self.assertEqual(found, kw.energies("KW-0001"))
        self.assertEqual(found, kw.energies("kw-0001"))
        self.assertEqual(found, kw.energies("j1j2-square-10x10-pbc-j2-0p5-sz0"))
        (lanczos,) = [e for e in found if e.text == "-0.49755(1)"]
        self.assertEqual((lanczos.energy, lanczos.error, lanczos.kind, lanczos.unit), (-0.49755, 0.00001, "upper bound", "J1 per site"))
        self.assertEqual(lanczos.url, "https://arxiv.org/abs/1304.2630")
        # A total printed in Pauli units is converted to the page
        (total,) = [e for e in kw.energies("KW-0036") if "2302.04919" in e.source]
        self.assertAlmostEqual(total.energy, -33.0219 / 64, places=6)
        self.assertEqual(kw.energies("mol-be-isolated-atom-s0")[0].unit, "Ha, total energy")

    def test_command_line(self):
        text = self.run_command("energies", "KW-0001", "--only", "references")
        self.assertIn("KW-0001  J₁–J₂ Heisenberg · Square", text)
        self.assertRegex(text, r"(?m)^-0\.49755\(1\)  upper bound  Same state with two Lanczos steps +Hu et al\., arXiv:1304\.2630, Table I$")
        self.assertNotIn(" neural ", text)
        with patch("shutil.get_terminal_size", return_value=os.terminal_size((90, 24))):
            out = StringIO()
            out.isatty = lambda: True
            with redirect_stdout(out):
                main(["energies", "KW-0001"])
        table = out.getvalue().split("\n\n", 1)[1].splitlines()
        self.assertEqual(max(map(len, table)), 90)
        self.assertEqual(len(table), 1 + len(kw.energies("KW-0001")))
        data = json.loads(self.run_command("energies", "KW-0001", "--only", "neural", "--json"))
        self.assertEqual({r["kind"] for r in data["energies"]}, {"neural"})
        self.assertIn("location", data["energies"][0])
        empty = next(k for k in self.registry if not self.files[k]["energies"])
        self.assertIn("No energies recorded", self.run_command("energies", empty))

    def test_failures_are_explained(self):
        with self.assertRaisesRegex(ValueError, "no benchmark 'KW-9999'"):
            kw.energies("KW-9999")
        with self.assertRaisesRegex(ValueError, "not a benchmark"):
            kw.models.J1J2(L=10, J2="0.52").energies()
        with self.assertRaisesRegex(SystemExit, "no benchmark"):
            self.run_command("energies", "KW-9999")
        with patch("ketworks.board.urlopen", side_effect=URLError("offline")), self.assertRaisesRegex(ConnectionError, "need a connection"):
            kw.energies("KW-0001")
        with patch("ketworks.board.urlopen", return_value=BytesIO(b"<html>")), self.assertRaisesRegex(ConnectionError, "no valid energies"):
            kw.energies("KW-0001")
        with patch("ketworks.board.urlopen", return_value=BytesIO(b'{"schema_version": 2}')), self.assertRaisesRegex(ValueError, "Upgrade"):
            kw.energies("KW-0001")

    def test_a_closed_pipe_is_not_an_error(self):
        code = ("import json, sys; from io import BytesIO; import ketworks.board as b; from ketworks.__main__ import main; "
                "data = json.dumps(json.load(sys.stdin)).encode(); b.urlopen = lambda *a, **k: BytesIO(data); main(['energies', 'KW-0001', '--json'])")
        read, write = os.pipe()
        os.close(read)
        with os.fdopen(write, "w") as closed:
            done = subprocess.run([sys.executable, "-c", code], input=json.dumps(self.files["KW-0001"]), stdout=closed, stderr=subprocess.PIPE, text=True, cwd=ROOT)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_example_of_the_documentation(self):
        blocks = re.findall(r"^```python\n(.*?)^```$", (ROOT / "pages/python.md").read_text(), re.M | re.S)
        (block,) = [b for b in blocks if ".energies()" in b]
        names = {"kw": kw}
        with redirect_stdout(StringIO()) as out:
            exec(block, names)
        self.assertIn("-0.515967(56) neural", out.getvalue())
        self.assertEqual(names["lowest"], names["problem"].energies()[0])


if __name__ == "__main__":
    unittest.main()
