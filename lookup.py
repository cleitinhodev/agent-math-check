"""Search and test the offline catalog. Stdout is JSON Lines."""
import argparse
import json
from pathlib import Path
import re
import runpy
import sys
import unicodedata



def tokens(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return set(re.findall("[a-z0-9]+", normalized.encode("ascii", "ignore").decode()))


def read(name):
    rows = Path(__file__).with_name(name).read_text(encoding="utf8").splitlines()
    items = {obj["id"]: obj for obj in map(json.loads, rows)}
    if len(items) != len(rows):
        raise ValueError("duplicate_id")
    return items


def lookup(query, *, exact=None, limit=None):
    notes = read("notes.jsonl")
    requests = read("recipes.jsonl")
    results = read("recipes.expected.jsonl")
    cases = read("cases.jsonl")
    if not notes or not (notes.keys() == requests.keys() == results.keys() == cases.keys()):
        raise ValueError("catalog_id_mismatch")
    words = tokens(query)
    ranked = []
    for key, note in notes.items():
        if exact is not None and key != exact:
            continue
        score = len(words & tokens(" ".join(note.values())))
        score += 3 * len(words & tokens(note["tags"] + " " + key))
        if score or not words:
            ranked.append((score, key))
    for _, key in sorted(ranked, key=lambda pair: (-pair[0], pair[1]))[:limit]:
        yield {**notes[key], **cases[key], "request": requests[key], "expected": results[key]}


def verify(rows):
    worker = runpy.run_path(str(Path(__file__).with_name("agent_math.py")))
    run = worker["run"]
    failures = []
    count = 0
    for row in rows:
        key = row["id"]
        if run(row["request"]) != row["expected"]:
            failures.append([key, "example"])
        count += 1
        for kind in ("counterexample", "invalid"):
            if kind == "invalid" and row["request"].get("mode") != "formula":
                continue
            test = row[kind]
            result = run(test["request"])
            if not test["expect"] or any(result.get(k) != v for k, v in test["expect"].items()):
                failures.append([key, kind])
            count += 1
    status = "failed" if failures else ("passed" if count else "no_match")
    return dict(version=worker["VERSION"], status=status, checks=count, failures=failures)


def emit(row):
    print(json.dumps(row, separators=(",", ":")))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("query", nargs="*")
    parser.add_argument("--id")
    parser.add_argument("--limit", type=int)
    group = parser.add_mutually_exclusive_group()
    for flag in ("brief", "request", "verify"):
        group.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("positive limit required")
    try:
        rows = lookup(" ".join(args.query), exact=args.id, limit=args.limit)
        if args.verify:
            report = verify(rows)
            emit(report)
            return int(report["status"] != "passed")
        for row in rows:
            if args.request:
                emit(row["request"])
            elif args.brief:
                emit({k: row[k] for k in ("id", "formula", "domain", "guard")})
            else:
                emit(row)
    except (OSError, ValueError, KeyError, TypeError):
        emit({"status": "error", "code": "catalog_invalid"})
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
