import json
import unittest
from pathlib import Path
from fractions import Fraction

from agent_math import run, UNITS, serve


def compare(a, b):
    return run(dict(mode="equivalence", left=a, right=b))


def quantity(op, target, *args):
    return run(dict(mode="units", steps=[dict(name="result", op=op, args=list(args), to=target)]))


class DimensionChecks(unittest.TestCase):
    def test_roundtrips(self):
        for src, (_, d1) in UNITS.items():
            for dst, (_, d2) in UNITS.items():
                r = quantity("convert", dst, ["7/11", src])
                if d1 != d2:
                    self.assertEqual(r["code"], "incompatible_target")
                else:
                    back = quantity("convert", src, [r["steps"][0]["value"], dst])
                    self.assertEqual(back["steps"][0]["value"], "7/11")

    def test_derived_units(self):
        for a, b, expected in [("in", "mm", "127/5"), ("kWh", "J", "3600000"),
                               ("Pa", "N/m^2", "1"), ("g/mL", "kg/m^3", "1000"),
                               ("cm^3", "mL", "1"), ("W", "kg*m^2/s^3", "1")]:
            self.assertEqual(quantity("convert", b, ["1", a])["steps"][0]["value"], expected)

    def test_bad_add(self):
        r = quantity("add", "m", ["1", "m"], ["1", "s"])
        self.assertEqual(r["code"], "incompatible_operands")

    def test_invalid(self):
        for label in ("m//s", "C", "m^99", "", "kw", "s/s/s"):
            self.assertEqual(quantity("convert", label, ["1","m"])["code"], "invalid_unit")
        self.assertEqual(quantity("div","m/s",["1","m"],["0","s"])["code"],"zero_denominator")

    def test_corrected_units(self):
        r = run({"mode":"units","steps":[
            dict(name="x",op="convert",args=[["1","m"]],to="cm",claim="10"),
            dict(name="y",op="add",args=["$x",["1","mm"]],to="mm",claim="1001")]})
        self.assertEqual(r["first_mismatch"], "x")
        self.assertTrue(r["steps"][1]["match"])

    def test_vectors(self):
        with Path("recipes.jsonl").open("rb") as f:
            rows = list(serve(f))
        self.assertEqual(rows, list(map(json.loads, Path("recipes.expected.jsonl").read_text().splitlines())))
        self.assertEqual(run({"mode":"describe"})["units"],sorted(UNITS))


class PolynomialChecks(unittest.TestCase):
    def test_equal(self):
        for l, r in [("(a+b)**2","a*a + 2*a*b + b**2"), ("0.1*x + 0.2*x","3*x/10"),
                     ("x**0","1"), ("-x**2","-(x*x)"), ("x/(y-y+2)", "x/2")]:
            self.assertEqual(compare(l,r)["status"],"equivalent")

    def test_many_roots(self):
        p = "*".join(f"(x-{i})" for i in range(16))
        self.assertEqual(compare(p,"0")["witness"], {"x":"16"})

    def test_witness(self):
        for i in range(1, 25):
            r = compare(f"(x+y)**2/{i}", f"(x*x+y*y)/{i}")
            x,y = [int(r["witness"][v]) for v in "xy"]
            self.assertEqual(Fraction(r["left"]), Fraction((x+y)**2,i))
            self.assertEqual(Fraction(r["right"]), Fraction(x*x+y*y,i))
            self.assertNotEqual(r["left"],r["right"])

    def test_unsupported(self):
        for source in ("x/x", "1/0", "f(x)", "a.b", "x**-1", "x**17",
                       "x^2", "x//2", "lambda", "2e6", "x**12*x**6", "(a+b+c+d+e)**12"):
            self.assertEqual(compare(source,"0")["status"], "error", source)

    def test_constants(self):
        r = compare("1/3", "0.333333333333333333")
        self.assertEqual(r["status"],"different")
        self.assertEqual(r["witness"],{})


class RetrievalChecks(unittest.TestCase):
    def test_lookup(self):
        from lookup import lookup
        rows = list(lookup(""))
        self.assertEqual(len(rows), 18)
        for row in rows:
            self.assertEqual(run(row["request"]), row["expected"])
        self.assertEqual(next(lookup("DOMINIO"))["id"], "catch-domain-loss")
        self.assertEqual(next(lookup("power kWh"))["id"], "power-time-energy")
        self.assertEqual(list(lookup("zzz")), [])
