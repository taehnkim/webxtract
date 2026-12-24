"""Restore benchmark inputs from public archives. Never request the article URLs."""

import csv
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

import pyarrow.parquet as pq

from metrics import day

HERE = Path(__file__).resolve().parent
FUNDUS = "https://codeload.github.com/flairNLP/fundus/tar.gz/393560e7f081e8e6c7224e27ec7e937263265330"
BLOG = "https://codeload.github.com/EzoeRyou/blog/zip/942b021898d8c44c8a4b0ff3e29298fab99d52ab"
NEWS = "https://huggingface.co/datasets/ispras-crawlers/newsxlm/resolve/e7b3dc65f564959869008b9968ad726ffb266638/data/train-{:05}-of-00165.parquet"
WEB = "https://huggingface.co/datasets/opendatalab/WebMainBench/resolve/5da0972e9b58d0c7891ae75053ced97c268f52e3/"


def manifest(suite, language=None):
    with (HERE / "manifests" / (suite + ".tsv")).open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for key in ("id", "url"):
        if len(set(r[key] for r in rows)) != len(rows):
            raise ValueError(f"Duplicate {key} in {suite}")
    selected = [r for r in rows if language is None or r["lang"] == language]
    if not selected:
        raise ValueError(f"No pages for {language} in {suite}")
    return selected


def digest(row):
    values = [row[k] for k in ("html", "body", "title", "author", "gold")]
    return hashlib.sha256(
        json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def fetch(cache, offline, name, url, span=None):
    path = cache / name
    if path.is_file():
        return path
    if offline:
        raise FileNotFoundError(f"Missing {path}. Run once without --offline.")
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        dst = Path(tmp) / "part"
        cmd = [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--location",
            "--retry",
            "3",
            "--connect-timeout",
            "15",
            "--max-time",
            "240",
            "--proto",
            "=https",
            "-o",
            str(dst),
        ]
        if span:
            size = (
                65536
                if span.startswith("-")
                else 1 + int(span.split("-")[1]) - int(span.split("-")[0])
            )
            cmd += ["--range", span, "--max-filesize", str(size), "-D", "-"]
        headers = subprocess.run(
            [*cmd, url], stdout=subprocess.PIPE, check=True
        ).stdout.decode("latin1")
        if span:
            ranges = re.findall(
                r"(?im)^content-range: bytes (\d+)-(\d+)/(\d+)", headers
            )
            if not ranges:
                raise ValueError(f"No content range for {name}")
            a, b, total = map(int, ranges[-1])
            want = f"{total - size}-{total - 1}" if span.startswith("-") else span
            if f"{a}-{b}" != want or dst.stat().st_size != size:
                raise ValueError(f"Invalid range for {name}")
        os.replace(dst, path)
    return path


class Text(HTMLParser):
    def __init__(self, blog=False):
        super().__init__()
        self.skip = 0
        self.strings = []
        self.ignore = {"script", "style", "template", "noscript"}
        if not blog:
            self.ignore.add("head")

    def handle_starttag(self, tag, attrs):
        if tag in self.ignore:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.ignore:
            self.skip = max(0, self.skip - 1)

    def handle_data(self, s):
        if not self.skip:
            self.strings.append(s)


def plain(html, blog=False):
    parser = Text(blog)
    parser.feed(html)
    parser.close()
    return " ".join(" ".join(parser.strings).split())


def clean(html):
    html = re.sub(
        r'<style\b[^>]*\bid="cc-extraStyle"[^>]*>.*?</style>',
        "",
        html,
        flags=re.I | re.S,
    )
    html = re.sub(r"</?marked-(?:tail|text)\b[^>]*>", "", html, flags=re.I)
    html = re.sub(r'\s+(?:data-anno-uid|cc-select)="[^"]*"', "", html)
    return re.sub(r'\s+class="\s*"', "", html.replace("mark-selected", ""))


def news_rows(part, files):
    shard, group, span = part.split(":")
    start = int(span.split("-")[0])

    # Parquet offsets address the full archive. Map them into this one range.
    class Segment(io.BytesIO):
        def seek(self, offset, whence=0):
            return (
                super().seek(offset - start if whence == 0 else offset, whence) + start
            )

        def tell(self):
            return super().tell() + start

    metadata = pq.read_metadata(io.BytesIO(files[f"{shard}.tail"].read_bytes()))
    reader = pq.ParquetFile(
        Segment(files[f"{shard}_{group}.data"].read_bytes()), metadata=metadata
    )
    rows = reader.read_row_group(
        int(group), columns=["uuid", "url", "html", "annotations"], use_threads=False
    )
    for r in rows.to_pylist():
        fields = defaultdict(list)
        for a in r["annotations"]:
            for label in a["labels"]:
                if (a["text"] or "").strip():
                    fields[label].append(a["text"].strip())
        yield dict(
            id=r["uuid"],
            url=r["url"],
            html=r["html"],
            body=" ".join(fields["text"]),
            title=" ".join(fields["title"]),
            author=fields["author"],
            date=fields["publication_date"],
        )


def fundus(path):
    with tarfile.open(path, "r:gz") as archive:
        files = {
            Path(entry.name.split("/test_data/", 1)[1]): archive.extractfile(
                entry
            ).read()
            for entry in archive
            if entry.isfile() and "/tests/resources/parser/test_data/" in entry.name
        }
    for f in sorted(files):
        if f.suffix != ".json":
            continue
        meta = json.loads(files[f.parent / "meta.info"])
        versions = json.loads(files[f])
        pages = sorted(
            p
            for p in files
            if p.parent == f.parent
            and p.name.endswith(".html.gz")
            and p.name[:-19] == f.stem
        )
        for p, (version, a) in zip(pages, versions.items(), strict=True):
            b = a["body"]
            body = "\n".join(
                b["summary"]
                + [v for s in b["sections"] for v in s["headline"] + s["paragraphs"]]
            )
            yield dict(
                id=f"{f.parent.name}-{f.stem}-{version}",
                url=meta[p.name]["url"],
                html=gzip.decompress(files[p]).decode(),
                body=body,
                title=a["title"],
                date=a["publishing_date"],
                author=a.get("authors"),
            )


def restore(rows, cache, offline):
    cache.mkdir(exist_ok=True, parents=True)
    requests = {}
    parts = set()
    for r in rows:
        part = r["part"]
        match r["source"]:
            case "nx":
                shard, group, span = part.split(":")
                url = NEWS.format(int(shard))
                requests[f"{shard}.tail"] = (url, "-65536")
                requests[f"{shard}_{group}.data"] = (url, span)
                parts.add(part)
            case "blog":
                requests["blog.zip"] = (BLOG,)
            case "fundus":
                requests["fundus.tar.gz"] = (FUNDUS,)
            case "body":
                requests[part + ".row"] = (WEB + "webmainbench.jsonl", part)
            case "web":
                requests["small.jsonl"] = (WEB + "WebMainBench_545.jsonl",)
            case _:
                raise ValueError("Unknown source")
    with ThreadPoolExecutor(6) as pool:
        files = dict(
            zip(
                requests,
                pool.map(lambda k: fetch(cache, offline, k, *requests[k]), requests),
                strict=True,
            )
        )
    ids = {r["id"]: r for r in rows}
    found = {}

    def add(item):
        k = item["id"]
        if k not in ids:
            return
        spec = ids[k]
        if k in found or item["url"] != spec["url"]:
            raise ValueError(f"Incorrect or duplicate input {k}")
        item.update(lang=spec["lang"], site=spec["site"], source=spec["source"])
        item["gold"] = day(item.pop("date", None), item["lang"])
        if digest(item) != spec["sha256"]:
            raise ValueError(f"HTML or labels changed for {k}. Check cache {cache}.")
        found[k] = item

    for part in sorted(parts):
        for item in news_rows(part, files):
            add(item)
    if "fundus.tar.gz" in files:
        for item in fundus(files["fundus.tar.gz"]):
            add(item)
    if "blog.zip" in files:
        with zipfile.ZipFile(files["blog.zip"]) as z:
            root = z.namelist()[0].split("/")[0]
            for r in rows:
                if r["source"] != "blog":
                    continue
                k = r["id"]
                h = z.read(f"{root}/{k}").decode()
                add(
                    dict(
                        id=k,
                        url="https://ezoeryou.github.io/blog/" + k,
                        html=h,
                        body=plain(
                            re.search("<article>(.*?)</article>", h, re.S)[1], True
                        ),
                        title=plain(re.search("<title>(.*?)</title>", h, re.S)[1]),
                        author=["江添亮"],
                        date=k[8:18],
                    )
                )
    for r in rows:
        if r["source"] != "body":
            continue
        item = json.loads(files[r["part"] + ".row"].read_bytes())
        add(
            dict(
                id=item["track_id"],
                url=item["url"],
                html=clean(item["html"]),
                body=plain(item["main_html"]),
                title=None,
                author=None,
            )
        )
    if "small.jsonl" in files:
        with files["small.jsonl"].open(encoding="utf8") as f:
            items = [r for r in map(json.loads, f) if r["track_id"] in ids]
        markdown = [r["groundtruth_content"].strip() for r in items]
        texts = json.loads(
            subprocess.check_output(
                ["node", HERE / "references.mjs"], input=json.dumps(markdown).encode()
            )
        )
        for r, body in zip(items, texts, strict=True):
            add(
                dict(
                    id=r["track_id"],
                    url=r["url"],
                    html=clean(r["html"]),
                    body=body,
                    title=None,
                    author=None,
                )
            )
    if ids.keys() != found.keys():
        raise ValueError(f"Missing {len(ids.keys() - found.keys())} pages")
    return [found[k] for k in ids]
