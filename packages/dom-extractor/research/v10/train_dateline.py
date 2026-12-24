"""Append a compact visible-date classifier to a v0.0.7 checkpoint.

Usage: python train_dateline.py base.js training.rows weights.js
The trailing head uses the same preorder encoding as train.serialize.
"""

import base64
import json
import math
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np


def fit(rows, cols, n, rate, anchor, depth=3):
    counts = Counter(r[-1] for r in rows)
    X = np.array([r[0] for r in rows], dtype=np.float32)
    y = np.array([r[1] for r in rows], dtype=float)
    w = np.array([1 / math.sqrt(counts[r[-1]]) for r in rows])
    w /= w.mean()
    # Smooth weak labels and temper the influence of repeated templates.
    y = (1 - anchor) * y + anchor * 0.5
    logits = np.zeros_like(y)
    # Quantize thresholds before training, matching the two-byte runtime.
    bins = {}
    for col in cols:
        u = np.unique(X[:, col])
        if len(u) < 2:
            continue
        cuts = (u[1:] + u[:-1]) / 2
        if len(cuts) > 48:
            cuts = cuts[np.linspace(0, len(cuts) - 1, 48).astype(int)]
        bits = (cuts.view(np.uint32) + 32768) >> 16
        limits = (bits << 16).view(np.float32)
        bins[col] = (bits, np.searchsorted(limits, X[:, col]))
    trees = []
    for _ in range(n):
        p = 1 / (1 + np.exp(-logits))
        g, h = (y - p) * w, p * (1 - p) * w

        def grow(ix, level):
            G, H = g[ix].sum(), h[ix].sum()
            best = 1.0
            if level and len(ix) >= 60:
                for col, (bits, b) in bins.items():
                    j = b[ix]

                    def sums(v):
                        return np.bincount(j, v, minlength=len(bits) + 1).cumsum()[:-1]

                    a, c = sums(g[ix]), sums(h[ix])
                    t = sums(None)
                    gain = (
                        a * a / (c + 3) + (G - a) ** 2 / (H - c + 3) - G * G / (H + 3)
                    )
                    gain[(t < 25) | (t > len(ix) - 25)] = 0
                    m = gain.argmax()
                    if gain[m] > best:
                        best, split = gain[m], (col, m)
            if best > 1:
                col, m = split
                bits, b = bins[col]
                left = b[ix] <= m
                return (
                    struct.pack("<BH", col, bits[m])
                    + grow(ix[left], level - 1)
                    + grow(ix[~left], level - 1)
                )
            q = round(rate * max(-3, min(3, G / (H + 3))) * 4096)
            logits[ix] += q / 4096
            return struct.pack(">H", 53248 + q)

        trees.append(grow(np.arange(len(y)), depth))
    return trees


def heads(b):
    def visit(i):
        if b[i] >= 160:
            return i + (6 if b[i : i + 2] == b"\xff\xff" else 2)
        return visit(visit(i + 3))

    i = 0
    while i < len(b):
        start = i
        i += 5
        for _ in range(b[start + 4]):
            i = visit(i)
        yield b[start:i]


def train(module, data, output):
    source = base64.b64decode(Path(module).read_text().split('"')[1])
    parts = list(heads(source))
    if len(parts) != 10:
        raise ValueError("Expected the ten-head v0.0.7 checkpoint")
    with open(data) as stream:
        rows = [json.loads(line) for line in stream]
    if not rows or any(
        len(x) != 51 or y not in (0, 1) or not site for x, y, site in rows
    ):
        raise ValueError("Invalid training data")
    columns = [
        *range(14),
        14,
        27,
        28,
        30,
        31,
        32,
        37,
        38,
        39,
        40,
        41,
        42,
        43,
        45,
        48,
        49,
        50,
    ]
    trees = fit(rows, columns, 24, 0.26, 0.015)
    parts.append(struct.pack("<fB", 0, len(trees)) + b"".join(trees))
    print(len(rows), len(parts[-1]))
    blob = base64.b64encode(b"".join(parts)).decode()
    Path(output).write_text('export default "' + blob + '";\n')


if __name__ == "__main__":
    train(*sys.argv[1:])
