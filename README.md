# agent-math-check · 0.1.0

Offline arithmetic tool for AI agents. Send named operations and optional predicted
values. Receive exact fractions, signed differences and the first failed claim.
One process can handle a stream of independent requests. Python 3.10+, standard library.

## Integrate

Run `python agent_math.py < examples.jsonl` or import `agent_math.run(request)`.
Register [request.schema.json](request.schema.json) as the input schema in your adapter.
See [AGENTS.md](AGENTS.md) for routing and retries. No registration or network calls happen automatically.

```json
{"steps":[{"name":"sale","op":"change","args":["100","-20"],"claim":"80"},{"name":"final","op":"change","args":["$sale","20"],"claim":"100"}]}
```

```json
{"version":"0.1.0","steps":[{"name":"sale","value":"80","match":true,"delta":"0"},{"name":"final","value":"96","match":false,"delta":"-4"}],"first_mismatch":"final","status":"mismatch"}
```

## Wire contract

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
