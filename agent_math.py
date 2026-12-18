"""Deterministic exact arithmetic for tool-calling agents."""
import ast
import json
import re
import sys
from fractions import Fraction

VERSION = "0.3.0"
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


# Dimensions in order length, mass, time. Factors convert to m, kg, s.
UNITS = {
    "1": (1, (0, 0, 0)),
    "mm": (Fraction(1, 1000), (1, 0, 0)),
    "cm": (Fraction(1, 100), (1, 0, 0)),
    "m": (1, (1, 0, 0)), "km": (1000, (1, 0, 0)),
    "in": (Fraction(127, 5000), (1, 0, 0)),
    "g": (Fraction(1, 1000), (0, 1, 0)), "kg": (1, (0, 1, 0)),
    "ms": (Fraction(1, 1000), (0, 0, 1)),
    "s": (1, (0, 0, 1)), "min": (60, (0, 0, 1)), "h": (3600, (0, 0, 1)),
    "L": (Fraction(1, 1000), (3, 0, 0)),
    "mL": (Fraction(1, 1000000), (3, 0, 0)),
    "N": (1, (1, 1, -2)), "Pa": (1, (-1, 1, -2)),
    "J": (1, (2, 1, -2)), "W": (1, (2, 1, -3)),
    "kW": (1000, (2, 1, -3)), "Wh": (3600, (2, 1, -2)),
    "kWh": (3600000, (2, 1, -2)),
}


def combine(left, right, sign):
    return tuple(a + sign*b for a, b in zip(left, right))


def unit(label):
    require(isinstance(label, str) and 1 <= len(label) <= 64, "invalid_unit")
    factor, dims = Fraction(1), (0, 0, 0)
    # One optional slash. The entire product after it is the denominator.
    parts = label.split("/")
    require(len(parts) <= 2, "invalid_unit")
    for side, part in enumerate(parts):
        for token in part.split("*"):
            match = re.fullmatch(r"([A-Za-z]+|1)(?:\^([1-6]))?", token)
            require(match and match[1] in UNITS, "invalid_unit")
            scale, vector = UNITS[match[1]]
            power = int(match[2] or 1) * (-1 if side else 1)
            factor *= Fraction(scale) ** power
            dims = combine(dims, vector, power)
    return factor, dims


def quantities(request, response):
    require(request.keys() <= {"id", "mode", "steps"}, "invalid_request")
    steps = request.get("steps")
    require(isinstance(steps, list) and 1 <= len(steps) <= 128, "invalid_steps")
    known = {}
    for i, step in enumerate(steps):
        response["index"] = i
        require(isinstance(step, dict) and
                {"name", "op", "args", "to"} <= step.keys() <=
                {"name", "op", "args", "to", "claim", "atol"}, "invalid_step")
        name, op, args = step["name"], step["op"], step["args"]
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name)
                and name not in known, "invalid_name")
        require(op in ("convert", "add", "sub", "mul", "div"), "invalid_op")
        require(isinstance(args, list) and len(args) == (1 if op == "convert" else 2),
                "invalid_args")
        inputs = []
        for arg in args:
            if isinstance(arg, str) and arg.startswith("$"):
                require(arg[1:] in known, "unknown_reference")
                inputs.append(known[arg[1:]])
            else:
                require(isinstance(arg, list) and len(arg) == 2, "invalid_quantity")
                scale, dim = unit(arg[1])
                inputs.append((bounded(literal(arg[0]) * scale), dim))
        value, dim = inputs[0]
        if op != "convert":
            other, dim2 = inputs[1]
            if op in ("add", "sub"):
                require(dim == dim2, "incompatible_operands")
            else:
                dim = combine(dim, dim2, 1 if op == "mul" else -1)
            value = OPS[op](value, other)
        scale, target = unit(step["to"])
        if dim != target:
            response.update(actual_dimension=list(dim), target_dimension=list(target))
            raise ValueError("incompatible_target")
        known[name] = bounded(value), dim
        record(response, step, bounded(value / scale), unit=step["to"])
    response.pop("index")
    return response


def record(response, step, value, **extra):
    name = step["name"]
    row = dict(name=name, value=str(value), **extra)
    require("atol" not in step or "claim" in step, "missing_claim")
    if "claim" in step:
        delta = value - literal(step["claim"])
        tol = literal(step.get("atol", "0"))
        require(tol >= 0, "invalid_tolerance")
        match = abs(delta) <= tol
        row.update(match=match, delta=str(delta))
        if not match:
            response.setdefault("first_mismatch", name)
            response["status"] = "mismatch"
        elif response["status"] == "computed":
            response["status"] = "matched"
    response["steps"].append(row)


# Sparse rational polynomials. Monomials are sorted tuples of variable names.
def put(poly, key, value):
    require(len(key) <= 16, "degree_limit")
    coef = bounded(poly.get(key, 0) + value)
    if coef:
        poly[key] = coef
    else:
        poly.pop(key, None)
    require(len(poly) <= 256, "term_limit")


def polynomial(source, variables, budget):
    require(isinstance(source, str) and 1 <= len(source) <= 512 and
            re.fullmatch(r"[A-Za-z0-9_ +*/().-]+", source), "invalid_expression")
    source = source.strip()
    try:
        root = ast.parse(source, mode="eval")
    except SyntaxError:
        raise ValueError("invalid_expression") from None
    require(sum(1 for _ in ast.walk(root)) <= 384, "expression_limit")

    def multiply(left, right):
        budget[0] -= len(left) * len(right)
        require(budget[0] >= 0, "work_limit")
        result = {}
        for x, a in left.items():
            for y, b in right.items():
                put(result, tuple(sorted(x + y)), a * b)
        return result

    def visit(node):
        if isinstance(node, ast.Constant):
            coef = literal(ast.get_source_segment(source, node))
            return {(): coef} if coef else {}
        if isinstance(node, ast.Name):
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", node.id), "invalid_variable")
            variables.add(node.id)
            require(len(variables) <= 12, "variable_limit")
            return {(node.id,): Fraction(1)}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return multiply({(): -1 if isinstance(node.op, ast.USub) else 1}, visit(node.operand))
        require(isinstance(node, ast.BinOp), "unsupported_expression")
        left = visit(node.left)
        if isinstance(node.op, ast.Pow):
            require(isinstance(node.right, ast.Constant) and type(node.right.value) is int
                    and 0 <= node.right.value <= 16, "invalid_power")
            result = {(): Fraction(1)}
            for _ in range(node.right.value):
                result = multiply(result, left)
            return result
        right = visit(node.right)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            sign = 1 if isinstance(node.op, ast.Add) else -1
            for key, coef in right.items():
                put(left, key, sign * coef)
            return left
        if isinstance(node.op, ast.Mult):
            return multiply(left, right)
        if isinstance(node.op, ast.Div):
            require(right.keys() <= {()}, "variable_denominator")
            return multiply(left, {(): Fraction(1) / right.get((), 0)})
        raise ValueError("unsupported_expression")

    return visit(root.body)


def substitute(poly, name, n):
    result = {}
    for key, coef in poly.items():
        put(result, tuple(v for v in key if v != name), coef * n ** key.count(name))
    return result


def compare(request, response):
    require({"left", "right"} <= request.keys() <= {"mode", "left", "right", "id"},
            "invalid_request")
    variables, budget = set(), [20000]
    left, right = [polynomial(request[k], variables, budget) for k in ("left", "right")]
    diff = left.copy()
    for key, coef in right.items():
        put(diff, key, -coef)
    if not diff:
        return dict(response, status="equivalent")
    # Preserve a nonzero residual at each substitution. A degree d nonzero
    # coefficient polynomial has at most d distinct roots over the rationals.
    witness = {}
    for name in sorted(variables):
        for n in range(17):
            trial = substitute(diff, name, n)
            if trial:
                diff = trial
                witness[name] = str(n)
                left, right = substitute(left, name, n), substitute(right, name, n)
                break
    return dict(response, status="different", witness=witness,
                left=str(left.get((), 0)), right=str(right.get((), 0)))


# Fields and their shapes are also exposed to agents through describe.
FORMULAS = {
    "weighted_mean": {"values": "vector", "weights": "vector"},
    "pooled_rate": {"successes": "vector", "trials": "vector"},
    "sample_variance": {"values": "vector"},
    "population_variance": {"values": "vector"},
    "regression_slope": {"x": "vector", "y": "vector"},
    "regression_intercept": {"x": "vector", "y": "vector"},
    "interpolate": dict.fromkeys(("x0", "y0", "x1", "y1", "x"), "scalar"),
    "bayes_binary": dict.fromkeys(("prior", "hit", "false_positive"), "scalar"),
    "mean_speed": {"distances": "vector", "speeds": "vector"},
}


def total(items):
    acc = Fraction(0)
    for item in items:
        acc = bounded(acc + bounded(item))
    return acc


def calculate(name, data):
    if name == "weighted_mean":
        xs, ws = data["values"], data["weights"]
        require(all(w >= 0 for w in ws), "negative_weight")
        weight = total(ws)
        require(weight > 0, "zero_weight")
        return total(x*w for x, w in zip(xs, ws)) / weight

    if name == "pooled_rate":
        successes, trials = data["successes"], data["trials"]
        require(all(a.denominator == b.denominator == 1 and 0 <= a <= b and b > 0
                    for a, b in zip(successes, trials)), "invalid_counts")
        return total(successes) / total(trials)

    if name.endswith("_variance"):
        xs = data["values"]
        divisor = len(xs) - int(name == "sample_variance")
        require(divisor > 0, "insufficient_data")
        mean = bounded(total(xs) / len(xs))
        return total((x - mean)**2 for x in xs) / divisor

    if name.startswith("regression_"):
        xs, ys = data["x"], data["y"]
        require(len(xs) >= 2, "insufficient_data")
        mx = bounded(total(xs) / len(xs))
        my = bounded(total(ys) / len(ys))
        xx = total((x - mx)**2 for x in xs)
        require(xx > 0, "constant_predictor")
        xy = total((x - mx)*(y - my) for x, y in zip(xs, ys))
        slope = bounded(xy / xx)
        return slope if name == "regression_slope" else my - slope*mx

    if name == "interpolate":
        a, b, x = data["x0"], data["x1"], data["x"]
        require(a != b, "coincident_points")
        require(min(a, b) <= x <= max(a, b), "extrapolation")
        t = bounded((x - a) / (b - a))
        return data["y0"] + t * (data["y1"] - data["y0"])

    if name == "bayes_binary":
        require(all(0 <= v <= 1 for v in data.values()), "invalid_probability")
        p = data["prior"]
        joint = p * data["hit"]
        evidence = bounded(joint + (1 - p)*data["false_positive"])
        require(evidence > 0, "impossible_evidence")
        return joint / evidence

    if name == "mean_speed":
        ds, vs = data["distances"], data["speeds"]
        require(all(d > 0 for d in ds) and all(v > 0 for v in vs), "nonpositive_leg")
        return total(ds) / total(d/v for d, v in zip(ds, vs))
    raise ValueError("invalid_formula")


def formula(request, response):
    require({"formula", "inputs"} <= request.keys() <=
            {"mode", "id", "formula", "inputs", "claim", "atol"}, "invalid_request")
    name, inputs = request["formula"], request["inputs"]
    require(isinstance(name, str) and name in FORMULAS, "invalid_formula")
    spec = FORMULAS[name]
    require(isinstance(inputs, dict) and inputs.keys() == spec.keys(), "invalid_inputs")
    data = {}
    lengths = set()
    for field, shape in spec.items():
        value = inputs[field]
        if shape == "vector":
            require(isinstance(value, list) and 1 <= len(value) <= 256, "invalid_vector")
            lengths.add(len(value))
            data[field] = [literal(x) for x in value]
        else:
            data[field] = literal(value)
    require(len(lengths) <= 1, "length_mismatch")
    result = bounded(calculate(name, data))
    record(response, dict(request, name=name), result)
    return response


def run(request):
    response = {"version": VERSION, "steps": []}
    index = None
    response["status"] = "computed"
    try:
        require(isinstance(request, dict),
                "invalid_request")
        if "id" in request:
            ident = request["id"]
            require(isinstance(ident, str) and
                    re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", ident), "invalid_id")
            response["id"] = ident
        mode = request.get("mode", "arithmetic")
        if mode == "formula":
            return formula(request, response)
        if mode == "units":
            return quantities(request, response)
        if mode == "equivalence":
            return compare(request, response)
        if mode == "describe":
            require(request.keys() <= {"id", "mode"}, "invalid_request")
            return dict(response, status="ready", modes={
                "formula": FORMULAS,
                "arithmetic": [*OPS, "round"],
                "units": ["convert", "add", "sub", "mul", "div"],
                "equivalence": "rational polynomial identity, **, constant denominators"
            }, units=sorted(UNITS), schema="request.schema.json", recipes="recipes.jsonl")
        require(mode == "arithmetic" and request.keys() <= {"mode", "id", "steps"},
                "invalid_request")
        steps = request.get("steps")
        require(isinstance(steps, list) and 1 <= len(steps) <= 128, "invalid_steps")
        values = {}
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
            record(response, step, value)
        return response
    except (ValueError, ZeroDivisionError) as error:
        code = "zero_denominator" if isinstance(error, ZeroDivisionError) else str(error)
        return dict(response, status="error", code=code, index=response.get("index", index))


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
