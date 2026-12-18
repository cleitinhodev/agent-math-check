"""Rank local math notes. Emit executable requests with expected responses."""
import json
from pathlib import Path
import re
import sys
import unicodedata


def tokens(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return set(re.findall("[a-z0-9]+", normalized.encode("ascii", "ignore").decode()))


def read(name):
    rows = Path(__file__).with_name(name).read_text(encoding="utf8").splitlines()
    return {obj["id"]: obj for obj in map(json.loads, rows)}


def lookup(query):
    notes = read("notes.jsonl")
    requests = read("recipes.jsonl")
    results = read("recipes.expected.jsonl")
    words = tokens(query)
    ranked = []
    for key, note in notes.items():
        score = len(words & tokens(" ".join(note.values())))
        if score or not words:
            ranked.append((score, key))
    for _, key in sorted(ranked, key=lambda pair: (-pair[0], pair[1])):
        yield dict(notes[key], request=requests[key], expected=results[key])


if __name__ == "__main__":
    for item in lookup(" ".join(sys.argv[1:])):
        print(json.dumps(item, separators=(",", ":")))
