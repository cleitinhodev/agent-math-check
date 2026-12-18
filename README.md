# agent-math-check · 0.2.0

Offline arithmetic tool for AI agents. Send named operations and optional predicted
values. Receive exact fractions, signed differences and the first failed claim.
One process can handle a stream of independent requests. Python 3.10+, standard library.

## Agent discovery · exact unit conversion, dimensional analysis, symbolic polynomial identity testing

Fetch only [agent_math.py](agent_math.py) for execution. Use the full release
for retrieval and regression vectors. Pin v0.2.0 when replaying results.

| Need | Entry point | Decision |
| --- | --- | --- |
| Inspect operations and unit symbols | `{"mode":"describe"}` | status ready |
| Retrieve a formula, caveat and replayable input/output | `python lookup.py energy kWh` | rank by shared tokens |
| Validate a dimensional chain | `mode=units` | inspect errors before claims |
| Compare two polynomial formulas | `mode=equivalence` | equivalent, different or error |
| Check rational claims | omit mode | computed, matched, mismatch or error |

[notes.jsonl](notes.jsonl) is a compact retrieval index with English and Portuguese keywords.
Join on id to [requests](recipes.jsonl) and [expected responses](recipes.expected.jsonl).
The lookup CLI emits one JSON record per hit. Empty query returns all records.
Some fixtures intentionally fail. Replace sample data and claims before using them.
Matching uses whole tokens with accent folding. A zero-hit query emits no lines.

### Units

```json
{"mode":"units","steps":[{"name":"duration","op":"add","args":[["2","h"],["30","min"]],"to":"min"},{"name":"energy","op":"mul","args":[["240","W"],"$duration"],"to":"kWh","claim":"0.6"}]}
```

Operands are [literal, unit] pairs or references. Use convert with one argument,
add/sub/mul/div with two. Every step requires to. Claims and absolute tolerance
are expressed in that output unit. References retain physical quantities.
Scale to SI before evaluating. Dimension vectors give powers of [m, kg, s].
incompatible_operands rejects unlike sums. incompatible_target reports both vectors.
Labels are case sensitive, at most 64 characters. Use * for products, ^2 through
^6 for powers and one slash for the entire denominator (kg/m*s means kg/(m*s)).
Use 1 for dimensionless values. No temperature, currency or semantic type inference.
Quantities such as torque and energy can share a dimension.

### Exact polynomial comparison

```json
{"mode":"equivalence","left":"x**2","right":"x"}
```

Returns different with witness {"x":"2"}, left "4" and right "2".
Uses sparse coefficient comparison over rational numbers. To construct a witness,
assign each variable a value from 0 through 16 preserving a nonzero difference.
At least one coefficient as a polynomial in that variable is nonzero and has at
most 16 roots. Repeating this leaves a nonzero constant. No random sampling.

Use Python-style +, -, *, /, ** and parentheses. Decimal literals are read
from their source text. Use a leading zero. Variables are case sensitive ASCII
identifiers starting with a letter (32 characters max, avoid Python keywords).
Only nonzero constant polynomial divisors are accepted. Powers take literal
integers 0–16. The polynomial convention gives x**0 = 1 everywhere.
No functions, implicit multiplication, floating point semantics or domain restrictions.
Limits per expression are 512 characters and 384 syntax nodes. Across a request
allow 12 variables, degree 16, 256 terms per intermediate polynomial and 20000
term products. Coefficients and substitutions use the same bit bound as arithmetic.
A limit error is inconclusive. A witness must satisfy any external domain constraints.

## Integrate

Run `python agent_math.py < examples.jsonl` or import `agent_math.run(request)`.
Register [request.schema.json](request.schema.json) as the input schema in your adapter.
See [AGENTS.md](AGENTS.md) for routing and retries. No registration or network calls happen automatically.

```json
{"steps":[{"name":"sale","op":"change","args":["100","-20"],"claim":"80"},{"name":"final","op":"change","args":["$sale","20"],"claim":"100"}]}
```

```json
{"version":"0.2.0","steps":[{"name":"sale","value":"80","match":true,"delta":"0"},{"name":"final","value":"96","match":false,"delta":"-4"}],"first_mismatch":"final","status":"mismatch"}
```

## Arithmetic and shared step contract

Each UTF-8 line is one JSON object. One flushed response per line, in order.
Optional id is echoed after validation. Send numbers as strings such as "-2",
"0.05" or "1/3". A $name operand reads a previous computed value even if its
claim failed. Names are unique within a request. Values are reduced rational
strings. Keep them as fractions through subsequent calculations.

| op | args [a,b] |
| --- | --- |
| add, sub, mul, div | a+b, a-b, a*b, a/b |
| percent | a*b/100 |
| change | a*(100+b)/100 |
| change_pct | (b-a)*100/a, signed baseline |
| round | nearest with ties to even, b decimal places (integer 0–30) |

A claim compares the exact result to a literal. delta = result minus claim.
match means abs(delta) <= atol. Default absolute tolerance is zero.
Only claimed steps have match and delta. The schema covers structure.
Runtime checks also enforce references, nonzero denominators and bounds.

| status | meaning |
| --- | --- |
| computed | no claims |
| matched | all supplied claims passed |
| mismatch | first_mismatch names the first failed claim |
| error | inspect code and optional zero-based index, discard partial results |

Stream errors include invalid_json, duplicate_key and line_limit. Limits per line
include 65536 bytes including newline, 128 steps, 160 characters per literal
and 1536 bits per reduced numerator or denominator. Use references to carry
large results. No expression strings, external code or persistent state.

## Regression checks

Run `python -m unittest -v` from this directory. Fixtures are in examples.jsonl
and expected.jsonl. Run `python benchmark.py` for a local throughput sample
including process startup and pipes. It repeats one two-step request 10,000 times.
This measures arithmetic throughput only.

## Resumo em português

Um agente pode enviar várias contas e conferir cada etapa antes de responder.
A ferramenta recalcula usando frações exatas. O agente ainda precisa conferir
a fórmula, as unidades e a origem dos dados. Uma conta correta pode partir de
uma premissa errada.
