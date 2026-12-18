"""Deterministic exact arithmetic for tool-calling agents."""
import json
import re
import sys
from fractions import Fraction

VERSION = "0.1.0"
LIMIT = 65536
OPS = {
    "add": lambda a, b: a + b,
    "sub": lambda a, b: a - b,
    "mul": lambda a, b: a * b,
    "div": lambda a, b: a / b,
    "percent": lambda a, b: a * b / 100,
    "change": lambda a, b: a * (100 + b) / 100,
    "change_pct": lambda a, b: (b - a) * 100 / a,
}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def literal(value):
    require(isinstance(value, str) and len(value) <= 160 and
            re.fullmatch(r"-?[0-9]+(?:[./][0-9]+)?", value), "invalid_number")
    return Fraction(value)


def bounded(x):
    require(max(x.numerator.bit_length(), x.denominator.bit_length()) <= 1536,
            "result_limit")
    return x


def run(request):
    response = {"version": VERSION, "steps": []}
    index = None
    try:
        require(isinstance(request, dict) and set(request) <= {"id", "steps"},
                "invalid_request")
        if "id" in request:
            ident = request["id"]
            require(isinstance(ident, str) and
                    re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", ident), "invalid_id")
            response["id"] = ident
        steps = request.get("steps")
        require(isinstance(steps, list) and 1 <= len(steps) <= 128, "invalid_steps")
        values = {}
        status = "computed"
        for index, step in enumerate(steps):
            require(isinstance(step, dict) and
                    {"name", "op", "args"} <= step.keys() <=
                    {"name", "op", "args", "claim", "atol"}, "invalid_step")
            name, op, args = step["name"], step["op"], step["args"]
            require(isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name)
                    and name not in values, "invalid_name")
            require(isinstance(op, str) and op in (*OPS, "round"), "invalid_op")
            require(isinstance(args, list) and len(args) == 2, "invalid_args")
            operands = []
            for arg in args:
                if isinstance(arg, str) and arg.startswith("$"):
                    require(arg[1:] in values, "unknown_reference")
                    operands.append(values[arg[1:]])
                else:
                    operands.append(literal(arg))
            a, b = operands
            if op == "round":
                require(b.denominator == 1 and 0 <= b <= 30, "invalid_places")
                value = round(a, int(b))
            else:
                value = OPS[op](a, b)
            values[name] = bounded(value)
            row = {"name": name, "value": str(value)}
            require("atol" not in step or "claim" in step, "missing_claim")
            if "claim" in step:
                delta = value - literal(step["claim"])
                tol = literal(step.get("atol", "0"))
                require(tol >= 0, "invalid_tolerance")
                match = abs(delta) <= tol
                row.update(match=match, delta=str(delta))
                if not match:
                    response.setdefault("first_mismatch", name)
                    status = "mismatch"
                elif status == "computed":
                    status = "matched"
            response["steps"].append(row)
        return dict(response, status=status)
    except (ValueError, ZeroDivisionError) as error:
        code = "zero_denominator" if isinstance(error, ZeroDivisionError) else str(error)
        return dict(response, status="error", code=code, index=index)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate_key")
    return obj


def serve(stream):
    while line := stream.readline(LIMIT + 1):
        if len(line) > LIMIT:
            while line and not line.endswith(b"\n"):
                line = stream.readline(LIMIT + 1)
            yield {"version": VERSION, "status": "error", "code": "line_limit"}
            continue
        try:
            yield run(json.loads(line.decode("utf8"), object_pairs_hook=unique))
        except (ValueError, RecursionError) as error:
            code = "duplicate_key" if str(error) == "duplicate_key" else "invalid_json"
            yield {"version": VERSION, "status": "error", "code": code}


if __name__ == "__main__":
    for result in serve(sys.stdin.buffer):
        print(json.dumps(result, separators=(",", ":")), flush=True)
