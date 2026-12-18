import json
from fractions import Fraction
from pathlib import Path
import random
import statistics
import subprocess
import sys
import unittest

from agent_math import run, FORMULAS
from lookup import lookup, verify


def call(name, **inputs):
    return run({"mode": "formula", "formula": name, "inputs": inputs})


def result(name, **inputs):
    return Fraction(call(name, **inputs)["steps"][0]["value"])


class CatalogTests(unittest.TestCase):
    def test_all_vectors(self):
        self.assertEqual(verify(lookup(""))["checks"], 45)
        self.assertEqual(verify(lookup(""))["status"], "passed")
        for row in lookup(""):
            for key in ("domain", "algorithm", "complexity", "guard", "common_error", "formula"):
                self.assertTrue(row[key])
            self.assertNotEqual(row["request"], row["counterexample"]["request"])

    def test_detect_bad_vector(self):
        row = next(lookup("", exact="weighted_mean"))
        row["expected"]["status"] = "error"
        self.assertEqual(verify([row])["failures"], [["weighted_mean", "example"]])
        self.assertEqual(verify([])["status"], "no_match")

    def test_describe(self):
        rows = list(lookup(""))
        keys = {r["id"] for r in rows if r["request"].get("mode") == "formula"}
        self.assertEqual(keys, set(run({"mode":"describe"})["modes"]["formula"]))
        schema = json.loads(Path("request.schema.json").read_text())
        modes = [s["properties"] for s in schema["oneOf"] if "formula" in s["properties"]]
        self.assertEqual({s["formula"]["const"] for s in modes}, keys)
        for spec in modes:
            name = spec["formula"]["const"]
            self.assertEqual(set(spec["inputs"]["required"]), set(FORMULAS[name]))

    def test_cli(self):
        command = [sys.executable, "-I", "lookup.py"]
        line = subprocess.check_output(command + ["--request", "--limit", "1", "taxa", "agregada"])
        self.assertEqual(run(json.loads(line))["steps"][0]["value"], "5/46")
        p = subprocess.run(command + ["--verify", "--id", "absent"], capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout)["status"], "no_match")

    def test_domain_errors(self):
        cases = [
            ("pooled_rate", dict(successes=["1/2"], trials=["1"]), "invalid_counts"),
            ("weighted_mean", dict(values=["0"], weights=["-1"]), "negative_weight"),
            ("weighted_mean", dict(values=["1"], weights=[]), "invalid_vector"),
            ("population_variance", dict(values=["1"]*257), "invalid_vector"),
            ("interpolate", dict(x="0", x0="1", x1="1", y0="1", y1="2"), "coincident_points"),
            ("bayes_binary", dict(prior="2", hit="1", false_positive="0"), "invalid_probability"),
            ("sample_variance", dict(values=[1,2]), "invalid_number"),
            ("mean_speed", dict(distances=["1"]), "invalid_inputs"),
            ("unknown", {}, "invalid_formula"),
        ]
        for name, data, code in cases:
            self.assertEqual(call(name, **data)["code"], code)

    def test_variance_reference(self):
        rng = random.Random(171)
        for _ in range(100):
            xs = [Fraction(rng.randrange(-100,101), 7) for _ in range(rng.randrange(2,30))]
            data = list(map(str, xs))
            self.assertEqual(result("sample_variance", values=data), statistics.variance(xs))
            self.assertEqual(result("population_variance", values=data), statistics.pvariance(xs))

    def test_regression_reference(self):
        rng = random.Random(203)
        for _ in range(100):
            x = [rng.randrange(-100, 100) for _ in range(15)]
            y = [rng.randrange(-100, 100) for _ in range(15)]
            reference = statistics.linear_regression(x, y)
            data = dict(x=list(map(str,x)), y=list(map(str,y)))
            for key in ("slope", "intercept"):
                actual = result("regression_" + key, **data)
                self.assertAlmostEqual(float(actual), getattr(reference, key), places=10)

    def test_boundaries(self):
        self.assertEqual(result("population_variance", values=["3"]), 0)
        self.assertEqual(result("bayes_binary", prior="0", hit="1", false_positive="1"), 0)
        self.assertEqual(result("interpolate", x0="5", y0="4", x1="1", y1="2", x="2"), Fraction(5,2))
        self.assertEqual(result("pooled_rate", successes=["0","3"], trials=["4","3"]), Fraction(3,7))
        self.assertEqual(result("weighted_mean", values=["99","1"], weights=["0","2"]), 1)
