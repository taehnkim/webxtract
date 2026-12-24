"""Paired page-level measurements with publisher-clustered intervals."""

import json
import random
import sys
from collections import defaultdict
from statistics import mean

from metrics import authors, f1, tokens


def read(path):
    with open(path, encoding="utf8") as f:
        for line in f:
            yield json.loads(line)


def score(r, p):
    lang = r["lang"]

    def similarity(s, t):
        return f1(tokens(s, lang), tokens(t, lang)) if s else None

    body = similarity(r["body"], p["b"])
    title = similarity(r["title"], p["t"])
    if title is not None:
        title = int(title >= 0.9)
    by = authors(r["author"])
    credit = int(by == authors(p["a"])) if by else None
    date = int(r["gold"] == p["d"]) if r["gold"] else None
    joint = None
    if None not in (body, title, credit, date):
        joint = int(body >= 0.9 and title and credit and date)
    unsigned = int(not p["a"]) if r.get("review") == "unsigned" else None
    return body, title, credit, date, joint, unsigned


def summarize(rows, seed, paired=True):
    groups = defaultdict(list)
    for domain, x, y in rows:
        if x is not None:
            groups[domain].append((x, y))
    if not groups:
        return None
    deltas = [
        (sum(b - a for a, b in values), len(values)) for values in groups.values()
    ]
    old, new = zip(*(pair for records in groups.values() for pair in records))
    result = dict(
        n=len(old),
        domains=len(groups),
        baseline=100 * mean(old),
        candidate=100 * mean(new),
    )
    if not paired:
        del result["baseline"]
    elif len(groups) > 1:
        rng = random.Random(seed)
        dist = []
        for _ in range(4000):
            diff, n = zip(*rng.choices(deltas, k=len(deltas)))
            dist.append(100 * sum(diff) / sum(n))
        dist.sort()
        result["delta95"] = [dist[100], dist[-101]]
    return result


def compare(corpus, baseline, candidate):
    buckets = defaultdict(list)
    seen = set()
    reviewed = False
    for r, a, b in zip(read(corpus), read(baseline), read(candidate), strict=True):
        if r["id"] != a["id"] or a["id"] != b["id"] or r["id"] in seen:
            raise ValueError("Unpaired or duplicate page")
        seen.add(r["id"])
        reviewed |= "review" in r
        first = score(r, a)
        row = (r["site"], first, score(r, b) if baseline != candidate else first)
        for group in [
            "overall",
            r["lang"],
            "source/" + r.get("source", r.get("src", "unknown")),
        ]:
            buckets[group].append(row)
    result = {}
    for group, rows in buckets.items():
        fields = {}
        keys = ("body", "title", "author", "date", "all4")
        if reviewed:
            keys += ("unsigned",)
        for i, field in enumerate(keys):
            fields[field] = summarize(
                [(d, x[i], y[i]) for d, x, y in rows],
                937 + i,
                paired=baseline != candidate,
            )
        result[group] = fields
    return result


if __name__ == "__main__":
    print(json.dumps(compare(*sys.argv[1:]), indent=2))
