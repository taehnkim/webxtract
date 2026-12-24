"""Append a small signature detector without refitting the existing classifiers."""

import base64
import json
import struct
import sys
from pathlib import Path
from train_dateline import heads, fit


def train(module, data, output):
    source = base64.b64decode(Path(module).read_text().split('"')[1])
    if len(list(heads(source))) != 11:
        raise ValueError("Expected the eleven-head rc.3 checkpoint")
    with open(data) as stream:
        rows = [json.loads(line) for line in stream]
    if not rows or any(
        len(x) != 10 or y not in (0, 1) or not site for x, y, site in rows
    ):
        raise ValueError("Bad input")
    # Slot 9 is the sampling source, unavailable at inference.
    trees = fit(rows, list(range(9)), 12, 0.28, 0.015, depth=2)
    extra = struct.pack("<fB", 0, len(trees)) + b"".join(trees)
    print(len(rows), sum(r[1] for r in rows), len(extra))
    blob = base64.b64encode(source + extra).decode()
    Path(output).write_text('export default "' + blob + '";\n')


if __name__ == "__main__":
    train(*sys.argv[1:])
