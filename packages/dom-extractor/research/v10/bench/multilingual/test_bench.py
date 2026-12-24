import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import reviewed
import sources
from score import compare, score


class BenchmarkTests(unittest.TestCase):
    def test_frozen_population(self):
        general = sources.manifest("general")
        multi = sources.manifest("multilingual")
        self.assertEqual((len(general), len(multi)), (661, 2933))
        self.assertEqual(
            len({r["id"] for r in general} & {r["id"] for r in multi}), 168
        )
        self.assertEqual(len({r["lang"] for r in multi}), 10)
        self.assertEqual(len(sources.manifest("multilingual", "ko")), 206)
        with self.assertRaises(ValueError):
            sources.manifest("multilingual", "xx")

    def test_missing_reference_is_unscored(self):
        r = dict(lang="zh", title=None, body="甲乙丙", author=[], gold=None)
        p = dict(b="甲乙丙", t="", a=[], d=None)
        self.assertEqual(score(r, p), (1, None, None, None, None, None))
        self.assertEqual(score(r, {**p, "b": ""})[0], 0)

    def test_byline_split_and_coverage(self):
        train = reviewed.labels("train")
        test = reviewed.labels("locked")
        held = list(test.values()) + list(reviewed.labels("dev").values())
        self.assertFalse(
            {x["site"] for x in train.values()} & {x["site"] for x in held}
        )
        for r in sources.manifest("multilingual"):
            if r["lang"] in ("zh", "ko", "ja") and r["source"] != "body":
                self.assertIn(
                    reviewed.apply(r, test)["review"], ("named", "unsigned", "unknown")
                )
        self.assertEqual(sum(r["status"] == "named" for r in test.values()), 435)
        self.assertEqual(sum(r["status"] == "unsigned" for r in test.values()), 181)

    def test_unsigned_is_scored_separately(self):
        r = dict(
            lang="ko", title=None, body="test", author=[], gold=None, review="unsigned"
        )
        p = dict(b="test", t="", a=[], d=None)
        self.assertEqual(score(r, p)[2:], (None, None, None, 1))
        self.assertEqual(score(r, {**p, "a": ["김서연"]})[-1], 0)
        self.assertIsNone(score({**r, "review": "unknown"}, p)[-1])

    def test_pair_alignment(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            a.write_text('{"id":"x"}\n')
            b.write_text('{"id":"y"}\n')
            with self.assertRaisesRegex(ValueError, "Unpaired"):
                compare(a, a, b)
            b.write_text("")
            with self.assertRaises(ValueError):
                compare(a, a, b)

    def test_offline_and_changed_reference(self):
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d)
            spec = dict(
                id="x",
                source="body",
                part="1-3",
                lang="ko",
                url="https://example.org",
                site="example.org",
                sha256="bad",
            )
            with self.assertRaises(FileNotFoundError):
                sources.restore([spec], cache, True)
            (cache / "1-3.row").write_text(
                json.dumps(
                    dict(
                        track_id="x",
                        url=spec["url"],
                        html="<p>text</p>",
                        main_html="text",
                    )
                )
            )
            with self.assertRaisesRegex(ValueError, "HTML or labels changed"):
                sources.restore([spec], cache, True)

    def test_unexpected_range_not_cached(self):
        def curl(cmd, **kwargs):
            Path(cmd[cmd.index("-o") + 1]).write_bytes(b"abc")
            return subprocess.CompletedProcess(
                cmd, 0, stdout=b"Content-Range: bytes 0-2/100\r\n"
            )

        with tempfile.TemporaryDirectory() as d, patch("sources.subprocess.run", curl):
            with self.assertRaisesRegex(ValueError, "Invalid range"):
                sources.fetch(Path(d), False, "p", "https://example.org", "1-3")
            self.assertFalse((Path(d) / "p").exists())
            self.assertEqual(
                sources.fetch(
                    Path(d), False, "p", "https://example.org", "0-2"
                ).read_bytes(),
                b"abc",
            )


if __name__ == "__main__":
    unittest.main()
