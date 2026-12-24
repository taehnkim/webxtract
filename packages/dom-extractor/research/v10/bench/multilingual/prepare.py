"""Rebuild the NewsXLM training, development and test splits from local parquet."""

import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq
import tldextract
from metrics import day


def selected_groups(folder):
    # Retain mixed-language groups and hash-sample up to 24 groups per language.
    mixed = []
    groups = defaultdict(list)
    for i in range(165):
        file = folder / f"train-{i:05}-of-00165.parquet"
        m = pq.read_metadata(file)
        for j in range(m.num_row_groups):
            stats = m.row_group(j).column(1).statistics
            (mixed if stats.min != stats.max else groups[stats.min]).append((i, j))
    yield from mixed
    for choices in groups.values():
        yield from sorted(
            choices, key=lambda pair: sha("newsxlm-2026-12-24:" + str(pair))
        )[:24]


def articles(folder):
    for i, j in selected_groups(folder):
        file = folder / f"train-{i:05}-of-00165.parquet"
        yield from (
            pq.ParquetFile(file)
            .read_row_group(
                j, columns=["uuid", "language", "site", "url", "html", "annotations"]
            )
            .to_pylist()
        )


tld = tldextract.TLDExtract(
    suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True
)


def domain(u):
    z = tld(u)
    return z.top_domain_under_public_suffix or z.fqdn


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def rank(t):
    return sha("wx8-domain-v1" + t)


def norm(t):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t).casefold())


langs = "zh ru es ko ja fr en de pt ar".split()
seen = set()
urls = set()
sigs = set()
by = defaultdict(lambda: defaultdict(list))


def consume(r):
    lang = r["lang"].split("-")[0]
    if lang not in langs or not r["html"].strip():
        return
    s = norm(r["body"])
    k = sha(s)
    u = re.sub(r"^https?://(www\.)?", "", r["url"]).split("#")[0].rstrip("/")
    if u in urls or k in seen or not s:
        return
    # Reject near-duplicates using shared long passages at several positions.
    spans = {sha(s[j : j + 90]) for j in range(0, len(s) - 89, 45)}
    if spans and len(spans & sigs) > 0.5 * len(spans):
        return
    sigs.update(spans)
    urls.add(u)
    seen.add(k)
    site = domain(r["url"])
    assert site
    r.update(site=site, lang=lang, gold=day(r["date"], lang))
    by[lang][site].append(r)


for r in articles(Path(sys.argv[1])):
    if r["language"].split("-")[0] not in langs:
        continue
    d = defaultdict(list)
    for a in r["annotations"]:
        for k in a["labels"]:
            if (a["text"] or "").strip():
                d[k].append(a["text"].strip())
    consume(
        dict(
            id=r["uuid"],
            lang=r["language"],
            url=r["url"],
            html=r["html"],
            title=" ".join(d["title"]),
            author=d["author"],
            date=d["publication_date"],
            body=" ".join(d["text"]),
            source="nx",
        )
    )

output = Path(sys.argv[2])
output.mkdir(exist_ok=False)
files = {
    s: (output / (s + ".jsonl")).open("w", encoding="utf8")
    for s in ("train", "dev", "test")
}
assigned = {}


def save(r, s):
    if assigned.setdefault(r["site"], s) != s:
        raise ValueError("Publisher spans multiple splits")
    print(json.dumps(r, ensure_ascii=False), file=files[s])


for language in sorted(langs, key=lambda language: len(by[language])):
    groups = by[language]
    print(language, len(groups), sum(map(len, groups.values())), flush=True)
    sites = sorted(groups, key=lambda s: (-len(groups[s]), rank(s)))
    # Assign the largest publishers first while balancing the byline counts.
    out = defaultdict(list)
    for site in sites:
        if site in assigned:
            out[assigned[site]].extend(groups[site])
    # Select groups with proportional representation of pages with bylines.
    for site in sites:
        if site in assigned:
            continue
        total = sum(map(len, groups.values()))
        target = min(300, max(210, round(total * 0.44)))
        frac = dict(test=target / total, dev=0.16, train=1 - target / total - 0.16)

        def cost(key):
            before = out[key]
            new = groups[site]
            return (2 * len(before) + len(new)) / frac[key] + (
                2 * sum(bool(r["author"]) for r in before) + len(new)
            ) * sum(bool(r["author"]) for r in new) / len(new) / frac[key]

        s = "test" if language == "ja" else min(frac, key=cost)
        out[s].extend(groups[site])
    for s, rows in out.items():
        print(
            s,
            len(rows),
            len(set(r["site"] for r in rows)),
            sum(bool(r["author"]) for r in rows),
            sum(bool(r["gold"]) for r in rows),
        )
        for r in rows:
            save(r, s)

for f in files.values():
    f.close()
