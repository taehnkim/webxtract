# Reproducing the multilingual checkpoint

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
