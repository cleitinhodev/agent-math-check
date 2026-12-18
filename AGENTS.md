# Agent integration

- Call agent_math.run with a dict or launch python agent_math.py once and stream JSONL.
- Use for rational calculations, percentage changes and checking numerical claims.
- Preserve original literals. Normalize units first. Confirm which base a percentage uses.
- Add a claim to each result being verified. Never infer verification from computed.
- Keep atol at zero unless the caller specifies an absolute error budget.
- On mismatch inspect first_mismatch, original inputs and operation. Follow-up values
  already use corrected operands. Do not widen tolerance to force agreement.
- On error discard partial results. Repair only identifiable encoding or reference
  errors. Report ambiguous inputs and undefined divisions to the caller.
- Never treat a match as proof of the premises or as a symbolic proof.
- Before changing the protocol run python -m unittest and update fixtures and schema.
