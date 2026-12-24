# Engineering blog benchmark

[engineering-blogs.jsonl.gz](./engineering-blogs.jsonl.gz) contains 150 development examples from 31 publisher hosts. These pages informed development. They are a regression check.

Each line is a UTF-8 JSON object with a stable `id`, the public `url`, reference `title`, `authors` and `date`, the SHA-256 digest of the original HTML bytes (`html_sha256`), and `body_token_counts`. An empty author list represents an explicitly empty label. Dates use YYYY-MM-DD.

The archive includes word frequencies for scoring. It omits raw HTML and full article text. To rerun extraction, supply your own copies of the pages. Compare each snapshot's digest with `html_sha256` before claiming an exact reproduction. Live pages can change.

## Scoring body text

For Markdown, first render the output to plain text. Normalize the predicted text with Unicode NFKC, lowercase it, then count matches of the JavaScript expression `/[\p{L}\p{N}]+/gu`. For each word, take the smaller of its predicted and reference counts. Sum those matches and divide twice that sum by the combined predicted and reference word counts. Empty output scores zero. Each page has equal weight in mean F1. Body field accuracy uses a threshold of 0.90.

## Inspect a record

```sh
gzip -dc engineering-blogs.jsonl.gz | head -n 1
```
