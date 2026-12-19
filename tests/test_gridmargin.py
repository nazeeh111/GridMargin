import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from gridmargin import capacity, certify, point, release, verify
from gridmargin.check import loads, read
from gridmargin.scenarios import compare, joint
from gridmargin.twin import render
from studies import bench
from studies.violation import violation


class Contract(unittest.TestCase):
    def setUp(self):
        self.m = read("examples/harbor.json")
        self.p = read("examples/harbor.proof.json")

    def test_standalone(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "gridmargin/check.py",
                "examples/harbor.json",
                "examples/harbor.proof.json",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("VERIFIED independent 28", proc.stdout)
        self.assertEqual(self.p, capacity(self.m, 120))

    def test_joint(self):
        case = joint(self.m)
        self.assertTrue(all(a["network_ok"] for a in case["alone"]))
        self.assertFalse(case["joint"]["network_ok"])
        self.assertGreater(case["joint"]["amps"][0], 86)
        self.assertLess(violation(self.m)["upper_mv"], 950000)

    def test_invalid(self):
        for k in (-1, True, 28.0, 29, 42):
            with self.assertRaises(ValueError):
                verify(self.m, dict(self.p, kw=k))
        for key in ("max_mv", "min_mv", "minutes", "error_va"):
            with self.assertRaises(ValueError):
                certify(dict(self.m, **{key: -1}), 0)
        with self.assertRaises(ValueError):
            loads('{"a":1,"a":2}')
        for field in ("clear", "cloud"):
            bad = deepcopy(self.p)
            bad["cells"][field].pop()
            self.assertIsNone(release(self.m, bad, fresh=True)["kw"])
            del bad["cells"][field]
            self.assertIsNone(release(self.m, bad, fresh=True)["kw"])
        for i in range(5):
            bad = deepcopy(self.p)
            bad["cells"]["cloud"][0][3][i] += 1000000
            self.assertIsNone(release(self.m, bad, fresh=True)["kw"])

    def test_stale(self):
        self.assertIsNone(release(self.m, self.p, fresh=False)["kw"])
        with self.assertRaises(TimeoutError):
            certify(self.m, 22, deadline=0)
        for m in (
            dict(self.m, epoch="next"),
            dict(self.m, topology="swap"),
            dict(self.m, error_va=16),
        ):
            self.assertIsNone(release(m, self.p, fresh=True)["kw"])
        self.m["lines"][1]["parent"] = -1
        self.assertIsNone(release(self.m, self.p, fresh=True)["kw"])
        stats = {}
        verify(
            self.m, certify(self.m, 28, prior=self.p, strategy="selective", stats=stats)
        )
        self.assertEqual(stats["reused"], 0)

    def test_updates(self):
        prior = certify(self.m, 24)
        for delta, basic in ((100, 4), (1400, 0)):
            m = deepcopy(self.m)
            m["states"]["cloud"]["base"][1][3][0] += delta
            for method, count in (("warm", 0), ("basic", basic), ("selective", 3)):
                stats = {}
                p = certify(m, 24, prior=prior, strategy=method, stats=stats)
                self.assertEqual(stats["reused"], count)
                verify(m, p)

    def test_energy(self):
        d = self.m["devices"][1]
        d["battery"][1] = 30000
        with self.assertRaisesRegex(ValueError, "energy"):
            certify(self.m, 24)
        d["battery"] = [26000, 100000, 26000, 950, 950]
        d["profile"][1] = -900
        with self.assertRaisesRegex(ValueError, "terminal"):
            certify(self.m, 24)
        d["kva"] = 1
        with self.assertRaisesRegex(ValueError, "inverter"):
            certify(self.m, 24)

    def test_mode(self):
        cp = capacity(self.m, 120, "coordinated")
        self.assertEqual(cp["kw"], 60)
        with self.assertRaises(ValueError):
            verify(self.m, dict(cp, mode="independent"))
        self.assertEqual(capacity(self.m, 120, method="convex")["kw"], 25)
        self.assertEqual(capacity(self.m, 120, "coordinated", "convex")["kw"], 53)
        self.assertEqual(
            [r["kw"] for r in compare(self.m)], [28, 60, 28, 60, 34, 75, 51, 88]
        )

    def test_nontrivial_tree(self):
        self.m["lines"].append(deepcopy(self.m["lines"][1]))
        for state in self.m["states"].values():
            for step in state["base"]:
                step.extend([[600, 100, 5, -50]] * 3)
        self.m["devices"][2]["at"] = 7
        p = certify(self.m, 15)
        bounds = verify(self.m, p)["cloud"][0]
        r = point(
            self.m, "cloud", 0, 15, "independent", [0.1, 0.9, 1, 0.4], -0.83, 0.91
        )
        for (lo, hi, peak, *_), v, i in zip(bounds, r["volts"], r["amps"], strict=True):
            self.assertTrue(lo <= 1000 * v <= hi and i * 1000 <= peak)

    def test_total_failure(self):
        real = bench.certify

        def broken(*args, **kw):
            if kw.get("strategy") == "warm":
                raise ValueError("injected")
            return real(*args, **kw)

        with patch.object(bench, "certify", broken):
            rows = bench.renewal(self.m, n=1)["summary"]
        self.assertEqual(len(rows), 16)
        self.assertTrue(
            all(
                r["failures"] == 1 and r["median_ms"] is None
                for r in rows
                if r["method"] == "warm"
            )
        )

    def test_twin_export(self):
        html = render(self.m)
        rows = json.loads(html.split("const rows=")[1].split(", $=")[0])
        self.assertEqual(len(rows), 8)
        for r in rows:
            verify(r["proof"]["model"], r["proof"])

    def test_archived(self):
        b = read("results/holdouts.json")
        self.assertEqual(
            {s: v["digests"] for s, v in b.items()}, read("studies/pins.json")
        )
        runs = read("results/challenge.json")["challenges"] + read("results/mixed.json")
        for case in b.values():
            runs.extend(case["challenges"])
        self.assertEqual(sum(r["runs"] for r in runs), 1792)
        self.assertFalse(any(r["outside"] for r in runs))
        self.assertTrue(Path("native/harbor.dss").exists())
