# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["Babel==2.19.0", "regex==2026.12.23", "pyarrow==27.0.0"]
# ///
"""Run the frozen general or multilingual suites using a local WebXtract bundle."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import reviewed
from score import compare
from sources import HERE, manifest, restore

PACKAGE = HERE.parents[3]
ROOT = PACKAGE.parents[1]
LANGS = "ar de en es fr ja ko pt ru zh".split()


def arguments():
    p = argparse.ArgumentParser(description=__doc__, prog="npm run bench --")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--general", action="store_true", help="Fundus and WebMainBench (default)"
    )
    mode.add_argument("--multilingual", action="store_true", help="All ten languages")
    mode.add_argument("--all", action="store_true", help="Run both suites separately")
    policy = p.add_mutually_exclusive_group()
    policy.add_argument(
        "--original-labels",
        action="store_true",
        help="Reproduce the original multilingual author annotations",
    )
    policy.add_argument(
        "--reviewed",
        action="store_true",
        help="Use reviewed personal bylines for zh, ko and ja in the multilingual suite",
    )
    p.add_argument("--lang", choices=LANGS, help="Select a single multilingual subset")
    p.add_argument(
        "--bundle",
        type=Path,
        default=PACKAGE / "dist/index.js",
        help="Candidate JS module",
    )
    p.add_argument(
        "--baseline", help="Git revision or JS module for a paired comparison"
    )
    p.add_argument(
        "--timing",
        action="store_true",
        help="Add interleaved text and Markdown timing with --baseline",
    )
    p.add_argument(
        "--cache", type=Path, default=ROOT / "runs/bench-v1", help="Local source cache"
    )
    p.add_argument("--offline", action="store_true", help="Require cached source files")
    p.add_argument(
        "--json", type=Path, help="Write machine-readable results to this path"
    )
    args = p.parse_args()
    if args.lang and (args.general or args.all):
        p.error("--lang selects the multilingual suite")
    if args.reviewed and (
        args.general or args.lang and args.lang not in ("zh", "ko", "ja")
    ):
        p.error("--reviewed applies to multilingual zh, ko and ja")
    if args.timing and not args.baseline:
        p.error("--timing needs --baseline")
    if not args.bundle.is_file():
        p.error(f"Cannot find {args.bundle}")
    return args


def baseline(ref, tmp):
    if not ref:
        return None
    if Path(ref).is_file():
        return Path(ref).resolve()
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
        cwd=ROOT,
        text=True,
    ).strip()
    path = tmp / "baseline.mjs"
    path.write_bytes(
        subprocess.check_output(
            ["git", "show", revision + ":packages/dom-extractor/dist/index.js"],
            cwd=ROOT,
        )
    )
    return path


def bundle_info(path):
    js = path.read_bytes()
    size = int(
        subprocess.check_output(
            [
                "node",
                "-e",
                "console.log(require('node:zlib').gzipSync(require('node:fs').readFileSync(0),{level:9}).length)",
            ],
            input=js,
        )
    )
    return {"sha256": hashlib.sha256(js).hexdigest(), "gzip_bytes": size}


def extract(bundle, corpus, out):
    with out.open("wb") as f:
        subprocess.run(["node", HERE / "run.mjs", bundle, corpus], stdout=f, check=True)
    return out


def report(scores, paired):
    print(
        "Scores in %, with eligible page counts"
        + (" and change in percentage points" if paired else "")
    )
    width = 22 if paired else 15
    fields = ("Body F1", "Title", "Author", "Date", "All four")
    if "unsigned" in scores["overall"]:
        fields += ("Unsigned",)
    print(f"{'Group':<15}" + "".join(f"{k:>{width}}" for k in fields))

    def cell(v):
        if not v:
            return "-"
        diff = f" {v['candidate'] - v['baseline']:+.2f}" if paired else ""
        return f"{v['candidate']:.2f}{diff} ({v['n']})"

    for group, metrics in scores.items():
        print(
            f"{group:<15}" + "".join(f"{cell(v):>{width}}" for v in metrics.values()),
            flush=True,
        )


def run(suite, args, base, tmp):
    specs = manifest(suite, args.lang)
    print(
        f"\n{suite} | {len(specs)} pages | {len({r['site'] for r in specs})} domains | verifying inputs",
        flush=True,
    )
    reviews = (
        reviewed.labels("locked")
        if not args.original_labels
        and suite == "multilingual"
        and args.lang in (None, "zh", "ko", "ja")
        else None
    )
    corpus = tmp / "pages.jsonl"
    with corpus.open("w", encoding="utf8") as f:
        for row in restore(specs, args.cache, args.offline):
            if reviews:
                row = reviewed.apply(row, reviews)
            print(json.dumps(row, ensure_ascii=False), file=f)
    print("Running extraction…", flush=True)
    current = extract(args.bundle, corpus, tmp / "candidate.out")
    old = extract(base, corpus, tmp / "baseline.out") if base else current
    scores = compare(corpus, old, current)
    groups = ["overall"] + sorted(k for k in scores if k.startswith("source/"))
    if suite == "multilingual":
        groups += sorted(set(scores) - set(groups))
    selected = {k: scores[k] for k in groups}
    report(selected, bool(base))
    result = {
        "pages": len(specs),
        "domains": len({r["site"] for r in specs}),
        "manifest_sha256": hashlib.sha256(
            json.dumps(specs, sort_keys=True).encode()
        ).hexdigest(),
        "scores": selected,
    }
    if reviews:
        result["review_sha256"] = hashlib.sha256(reviewed.PATH.read_bytes()).hexdigest()
        print(
            "Reviewed bylines. Unsigned = fraction correctly left empty, reported separately."
        )
    if args.timing:
        raw = subprocess.check_output(
            ["node", HERE / "time.mjs", base, args.bundle, corpus]
        )
        result["latency_ms"] = {}
        for line in raw.splitlines():
            row = json.loads(line)
            timing = {"pages": len(row["ids"])}
            print(row["format"], timing["pages"], "pages (ms)")
            for name, (a, b) in zip(
                ("p50", "p90", "p95"), row["percentiles"], strict=True
            ):
                timing[name] = {"baseline": a, "candidate": b}
                print(f"  {name}  {a:.3f} -> {b:.3f}  ({100 * (b / a - 1):+.1f}%)")
            result["latency_ms"][row["format"]] = timing
    return result


def main():
    args = arguments()
    suites = (
        ["general", "multilingual"]
        if args.all
        else [
            "multilingual"
            if args.multilingual or args.lang or args.reviewed
            else "general"
        ]
    )
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        base = baseline(args.baseline, tmp)
        result = {
            "node": subprocess.check_output(["node", "-v"], text=True).strip(),
            "candidate": bundle_info(args.bundle),
        }
        if base:
            result["baseline"] = bundle_info(base)
        print(
            f"Candidate: {args.bundle} ({result['candidate']['gzip_bytes']:,} bytes gzipped)"
        )
        if base:
            print(
                f"Baseline: {args.baseline} ({result['baseline']['gzip_bytes']:,} bytes gzipped)"
            )
        result["suites"] = {s: run(s, args, base, tmp) for s in suites}
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        sys.exit(f"Benchmark failed: {e}")
