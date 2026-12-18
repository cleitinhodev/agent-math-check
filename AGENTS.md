# Agent integration

- Call agent_math.run with a dict or launch python agent_math.py once and stream JSONL.
- Use for rational calculations, percentage changes and checking numerical claims.
- Preserve original literals. Use units mode for dimensional inputs. Confirm which base a percentage uses.
- Add a claim to each result being verified. Never infer verification from computed.
- Keep atol at zero unless the caller specifies an absolute error budget.
- On mismatch inspect first_mismatch, original inputs and operation. Follow-up values
  already use corrected operands. Do not widen tolerance to force agreement.
- On error discard partial results. Repair only identifiable encoding or reference
  errors. Report ambiguous inputs and undefined divisions to the caller.
- Never treat a match as proof of the premises or as a symbolic proof.
- Before changing the protocol run python -m unittest and update fixtures and schema.

## Retrieval and routing

1. Inspect {"mode":"describe"} or search notes via python lookup.py QUERY.
2. Check each guard. Adapt only the request. Expected values belong to the sample.
3. For units use [number, symbol] pairs and explicit targets. Do not coerce unsupported units.
4. For polynomial equivalence replay a different result using the returned witness.
   Check domain restrictions separately. On error route to a suitable solver.
5. Pin the release when recording regression cases. The worker is stateless.

## Catalog protocol v0.3.0

- Search cheaply with python -I lookup.py --brief --limit 3 QUERY.
- Fetch an exact record via python -I lookup.py --id ID. Inspect domain and
  common_error. Check that the quantity requested matches the formula.
- Use python -I lookup.py --verify --id ID before adapting a sensitive calculation.
  The counterexample is an intentionally failing probe. Its expect object is partial.
- Copy request, replace inputs, remove fixture claims and insert only independent
  predictions. Keep paired vectors aligned. Keep rates in [0,1].
- Use new version branches for releases. Preserve prior version refs.
