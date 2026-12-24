# WebXtract regression benchmarks

Run the same text extractor on frozen snapshots. The default suite covers general web pages and news. The multilingual suite uses the original 2,933-page evaluation. Each suite reports overall scores, a source breakdown and the number of eligible references for each field. The multilingual suite also breaks down results by language.

## Run from a checkout

Install Node 20+, [uv](https://docs.astral.sh/uv/) and curl. From the repository root, run the following commands. The first run downloads pinned inputs into the ignored `runs/bench-v1/` directory. Subsequent runs reuse them.

```sh
cd packages/dom-extractor
npm install
npm run bench
npm run bench -- --multilingual
npm run bench -- --lang ko
npm run bench -- --all --baseline v0.0.7 --json comparison.json
```

Use `ar de en es fr ja ko pt ru zh` for Arabic, German, English, Spanish, French, Japanese, Korean, Portuguese or Chinese. A language filter implicitly selects the multilingual suite. Use `--general` to explicitly select the default. The general and multilingual suites share 168 Fundus articles, so `--all` reports them separately.

- The candidate defaults to `dist/index.js`. After changing the extractor, run `npm run build` when the source weights are available or pass a compiled module with `--bundle path/to/candidate.mjs`. A public checkout without the training checkpoint uses the committed bundles.
- `--baseline` accepts a local Git revision with a tracked bundle or a JavaScript module path. Fetch the tag first in shallow clones. Positive changes indicate higher accuracy. JSON includes paired 95% intervals from 4,000 whole-domain bootstrap samples where there are at least two domains.
- Add `--timing` with a baseline for interleaved text and Markdown measurements. The timer samples up to 50 pages per language, warms up each build, then reports p50, p90 and p95 over page medians from five passes. Run without other heavy workloads. The reported bundle size uses gzip level 9 on the candidate module.
- Use `--offline` after the first run or `--cache /path/to/cache` to share downloads between checkouts. Cold downloads total about 128 MB for general and 171 MB for multilingual, with one shared archive. A missing row, bad range, extraction exception or changed HTML or label fails the run. If the local cache is damaged, choose an empty cache and retry.
- To skip uv, set `BENCH_PYTHON` to a Python 3.12 or 3.13 interpreter with the dependencies pinned in [bench.py](bench.py). A virtual environment in this directory named `.venv` is also detected. Run `python test_bench.py` in that environment to test the harness.

## Frozen inputs

[General URLs and IDs](manifests/general.tsv) · [Multilingual URLs and IDs](manifests/multilingual.tsv) · [Pinned download URLs and restoration code](sources.py) · [Reference run against v0.0.7](v0.0.8-rc.3.json)

| Source | General | Multilingual | References |
| --- | ---: | ---: | --- |
| [Fundus](https://github.com/flairNLP/fundus/tree/393560e7f081e8e6c7224e27ec7e937263265330/tests/resources/parser/test_data) (`fundus`) | 208 | 168 | Parser test pages and expected article fields |
| [WebMainBench 545](https://huggingface.co/datasets/opendatalab/WebMainBench/blob/5da0972e9b58d0c7891ae75053ced97c268f52e3/WebMainBench_545.jsonl) (`web`) | 453 | 0 | English subset, body from the Markdown reference |
| [NewsXLM](https://huggingface.co/datasets/ispras-crawlers/newsxlm/tree/e7b3dc65f564959869008b9968ad726ffb266638/data) (`nx`) | 0 | 2,605 | Labeled text nodes, headlines, credits and dates |
| [WebMainBench](https://huggingface.co/datasets/opendatalab/WebMainBench/blob/5da0972e9b58d0c7891ae75053ced97c268f52e3/webmainbench.jsonl) (`body`) | 0 | 40 | Japanese and Korean pages, body from annotated HTML |
| [Japanese blog](https://github.com/EzoeRyou/blog/tree/942b021898d8c44c8a4b0ff3e29298fab99d52ab) (`blog`) | 0 | 120 | One author and template, dated article paths |

The TSV files include each article URL, source ID, language, publisher domain, source location and a SHA-256 digest of the ordered JSON array of HTML, body, title, author and normalized date. For NewsXLM, `part` holds the shard, row group and inclusive byte range. For the 40 WebMainBench pages, it holds the inclusive byte range. Other sources use the record ID in a full archive. The runner requests only the pinned archives and byte ranges. It never crawls the live article URLs. Third-party material remains with its upstream hosts.

## Scoring

Body is mean token F1. Title passes at F1 ≥ 0.90. Both use Unicode normalization and character bigrams for Chinese and Japanese. Authors require an exact normalized set, dates an exact calendar day. All four requires both text fields to reach 0.90 and both metadata fields to match. Unlabeled fields are excluded, including unknown authors. For example, only 204 general pages have all four references.

These are repeatable regression sets. The general suite is separate from the historical 710-page RSS evaluation. Some original multilingual byline labels identify publishers or include email addresses. Read the [original label audit and limitations](../../../../../../docs/v0.0.8-multilingual.md) before interpreting scores. Keep new publishers aside for a future blind test.

## Reviewed bylines in rc.4

The multilingual suite now applies [the review file](manifests/bylines.tsv) to Chinese, Korean and Japanese articles after verifying the original data. Use `--original-labels` to reproduce rc.3's uncorrected comparison. The general suite always uses its original references, even on overlapping pages.

Each review has a stable ID, URL, publisher, split, evidence category and one of three statuses. Names are separated by a vertical bar. The exact author metric scores only `named` pages. `unsigned` measures whether the extractor correctly returned no personal byline. `unknown` excludes the byline from both measures. The 40 body-only pages remain body-only. A comparison is meaningful only when both bundles use the same review file.

The audit used grouped inspection of archived HTML byline snippets, byline links, reporter signatures and datelines, plus programmatic checks for literal name evidence. Repeated templates were checked together. There was no independent second annotation pass. The named references retain credited writers, including pseudonyms and credited translators. They omit photo-only credits, incidental quotes, site editors, email addresses and job titles. A source or organization alone cannot establish a personal byline. Ambiguous and unverified examples stay unknown. The labels concern only the supplied snapshots. [Results and limits](../../../../../../docs/v0.0.8-byline-review.md)

### Refit the signature classifier

Follow the NewsXLM preparation and date fitting sections below through the command that creates `candidate.js`. That eleven-head checkpoint is the input to this step. Run the final build and tests only after fitting the signature classifier. The original unspecialized weights are required for retraining. The benchmark itself works from the committed bundles.

```sh
python "$b/reviewed.py" "$WORK/news/train.jsonl" > "$WORK/bylines.train"
node "$d/credit_rows.mjs" "$WORK/bylines.train" > "$WORK/bylines.rows"
python "$d/train_credit.py" "$WORK/candidate.js" "$WORK/bylines.rows" "$WORK/rc4.js"
cp "$WORK/rc4.js" "$d/weights.js"
npm run build
npm test
```

The training export accepts only the frozen training IDs, checks publisher separation and rejects incomplete or duplicate inputs. Expect 301 pages, 7,091 candidate rows, 328 positive candidates and 139 bytes of additional tree data. The 221 development pages and 616 scored evaluation pages were excluded from fitting.

## Reproducing the multilingual checkpoint

Run these commands from `packages/dom-extractor` in a checkout with the package's dev dependencies installed. Keep corpora and the original, unspecialized ten-head checkpoint outside Git. The checked-in JavaScript bundles already include the trained candidate. The local workspace also retains the full training checkpoint under `research/v10/weights.js`, which is ignored by Git.

## Prepare the main dataset

Use Python 3.12 or 3.13 and install the packages in `requirements.txt` into a virtual environment. Put the 165 [NewsXLM parquet shards](https://huggingface.co/datasets/ispras-crawlers/newsxlm/tree/e7b3dc65f564959869008b9968ad726ffb266638/data) together in one folder. Set `PARQUET` to that folder and `WORK` to an existing private working directory. The output directory `$WORK/news` must be new.

```sh
d=research/v10
b=$d/bench/multilingual
python "$b/prepare.py" "$PARQUET" "$WORK/news"
wc -l "$WORK"/news/*.jsonl
```

Expect 2,660 training pages, 1,047 development pages and 2,605 test pages. Only the main dataset is needed for training. For the broader comparison, the original local run contains a separate locked file with supplemental references. See the [source revisions and label caveats](../../../../../../docs/v0.0.8-multilingual.md).

## Fit the date classifier

Set `BASE_WEIGHTS` to the archived 0.0.7 source checkpoint. The compressed weights inside a release are specialized for a different feature layout. Use a disposable checkout for rebuilding, with no existing `weights.js`. The build script checks both bundle sizes.

```sh
node "$d/datelines.mjs" "$WORK/news/train.jsonl" > "$WORK/date.rows"
python "$d/train_dateline.py" "$BASE_WEIGHTS" "$WORK/date.rows" "$WORK/candidate.js"
test ! -e "$d/weights.js" && cp "$WORK/candidate.js" "$d/weights.js" && npm run build
npm test
node --test "$d/runtime.test.mjs"
node "$d/bench/parity.mjs" --source dist/index.js dist/browser.js "$WORK/news/dev.jsonl"
```

The reference run produced 5,317 rows. The trainer appends a 748-byte head and preserves the original ten byte sequences. Its only inputs are the candidate vector, a day-match label and a domain for sample weighting. No site or language identifier is supplied at inference.

## Compare frozen bundles

The score command requires identical ordered IDs, including when a field is missing. It reports page counts and domain counts per field, along with a paired domain bootstrap. Use `dev.jsonl` for iteration. Keep a new publisher split in reserve for a future blind evaluation.

```sh
git show v0.0.7:packages/dom-extractor/dist/index.js > "$WORK/base.mjs"
pages="$WORK/news/test.jsonl"
node "$b/run.mjs" "$WORK/base.mjs" "$pages" > "$WORK/base.out"
node "$b/run.mjs" dist/index.js "$pages" > "$WORK/candidate.out"
python "$b/score.py" "$pages" "$WORK/base.out" "$WORK/candidate.out"
node "$b/time.mjs" "$WORK/base.mjs" dist/index.js "$pages" > "$WORK/timing.jsonl"
```

Timing selects up to 50 pages per language. Each output line contains p50, p90 and p95 in that order, with each pair ordered baseline then candidate. The original comparison used the combined 2,933-page corpus. Timing the NewsXLM subset chooses a different sample.
