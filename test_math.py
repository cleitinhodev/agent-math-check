import io
import json
import unittest
from pathlib import Path
from agent_math import run, serve


def step(op, a, b, name="x", **kw):
    return dict(name=name, op=op, args=[a, b], **kw)


def calc(*steps):
    return run({"steps": list(steps)})


class Checks(unittest.TestCase):
    def test_vectors(self):
        with Path("examples.jsonl").open("rb") as f:
            self.assertEqual(list(serve(f)), list(map(json.loads, Path("expected.jsonl").read_text().splitlines())))

    def test_corrected_chain(self):
        r = calc(step("sub", "4", "1", claim="4"),
                 step("mul", "$x", "2", "y", claim="7"))
        self.assertEqual((r["first_mismatch"], r["steps"][1]["value"]), ("x", "6"))

    def test_inverse(self):
        for a in range(-50, 51):
            for b in range(1, 51):
                r = calc(step("div", str(a), str(b)), step("mul", "$x", str(b), "y", claim=str(a)))
                self.assertEqual(r["status"], "matched")

    def test_tolerance(self):
        self.assertEqual(calc(step("percent", "50", "5", claim="2.49", atol="0.01"))["status"], "matched")

    def test_round_even(self):
        for n, target in [("-2.5","-2"), ("3.5","4")]:
            self.assertEqual(calc(step("round", n, "0"))["steps"][0]["value"], target)

    def test_change(self):
        self.assertEqual(calc(step("change_pct", "80", "96"))["steps"][0]["value"], "20")

    def test_invalid(self):
        for s, code in [
            (step("div","1","0"), "zero_denominator"),
            (step("add","1/0","2"), "zero_denominator"),
            (step("add",0.1,"1"), "invalid_number"),
            (step("mul","$x","2"), "unknown_reference"),
            (step("add","1","1",atol="1"), "missing_claim"),
            (step("round","1","31"), "invalid_places"),
            (step("add","1","1",claim="2",atol="-1"), "invalid_tolerance"),
            (step("eval","1","1"), "invalid_op")]:
            self.assertEqual(calc(s)["code"], code)

    def test_growth(self):
        steps = [step("mul","9"*160,"9"*160,"x0")]
        for i in range(1, 5):
            steps.append(step("mul",f"$x{i-1}",f"$x{i-1}",f"x{i}"))
        self.assertEqual(calc(*steps)["code"], "result_limit")

    def test_recovery(self):
        data = b'{"a":1,"a":2}\n\xff\n'+b' '*90000+b'\n'+Path("examples.jsonl").read_bytes()
        rows = list(serve(io.BytesIO(data)))
        self.assertEqual([r["code"] for r in rows[:3]], ["duplicate_key","invalid_json","line_limit"])
        self.assertEqual(rows[-1]["status"], "matched")

    def test_long_chain(self):
        steps = [step("div","1","3","x0")]
        for i in range(1,128):
            steps.append(step("add",f"$x{i-1}","1/3",f"x{i}"))
        self.assertEqual(calc(*steps)["steps"][-1]["value"], "128/3")
