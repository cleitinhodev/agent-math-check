import json
import subprocess
import sys
import time
from pathlib import Path

sample = Path("examples.jsonl").read_bytes().splitlines()[0] + b"\n"
start = time.perf_counter()
out = subprocess.check_output([sys.executable, "agent_math.py"], input=sample * 10000)
elapsed = time.perf_counter() - start
rows = out.splitlines()
assert len(rows) == 10000 and all(json.loads(r)["first_mismatch"] == "final" for r in rows)
print(json.dumps({"requests": 10000, "seconds": elapsed, "requests_per_second": int(10000 / elapsed)}))
