"""Independent field normalization used for the NewsXLM comparison."""

import datetime
import functools
import re
import unicodedata
from collections import Counter

import regex as rx
from babel import Locale
from babel.dates import get_month_names


def normalize(s):
    return unicodedata.normalize("NFKC", s or "").casefold()


def words(s):
    return rx.findall(r"[\p{L}\p{N}\p{M}]+", normalize(s))


def tokens(s, lang):
    w = words(s)
    if lang.split("-")[0] in {"zh", "ja", "my", "th", "km", "lo"}:
        x = "".join(w)
        return [x[i : i + 2] for i in range(len(x) - 1)] if len(x) > 1 else w
    return w


def f1(a, b):
    if not a or not b:
        return 0
    return 2 * sum((Counter(a) & Counter(b)).values()) / (len(a) + len(b))


def authors(s):
    if not s:
        return set()
    if isinstance(s, str):
        s = [s]
    return {
        " ".join(w)
        for name in s
        if isinstance(name, str)
        for part in re.split(r"[,;、，；]|\s+(?:and|&)\s+", name, flags=re.I)
        if (w := words(re.sub(r"^\s*by\s+", "", part, flags=re.I)))
    }


@functools.lru_cache(None)
def months(lang):
    d = {}
    for loc in ["en", lang.split("-")[0]]:
        try:
            locale = Locale.parse(loc)
        except Exception:
            continue
        for width in ["wide", "abbreviated"]:
            for ctx in ["format", "stand-alone"]:
                for m, v in get_month_names(width, ctx, locale).items():
                    w = " ".join(words(v))
                    if len(w) >= 2 and not re.search(r"\d", w):
                        d[w] = m
    return d


def valid(y, m, d):
    try:
        return datetime.date(y, m, d).isoformat()
    except ValueError:
        return None


def dates(s, lang):
    s = normalize(s)
    s = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in s)
    found = set()
    for m in re.finditer(
        r"(?<!\d)((?:19|20)\d{2})\s*[-./年년]\s*(\d{1,2})\s*[-./月월]\s*(\d{1,2})(?!\d)",
        s,
    ):
        found.add(valid(*map(int, m.groups())))
    for m in re.finditer(
        r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*((?:19|20)\d{2})(?!\d)", s
    ):
        a, b, y = map(int, m.groups())
        if a > 12 or a == b:
            found.add(valid(y, b, a))
        elif b > 12:
            found.add(valid(y, a, b))
    # Localized month names with a four-digit Gregorian year, allowing common connectors.
    w = rx.findall(r"[\p{L}\p{M}]+|\d+", re.sub(r"\d{1,2}:\d\d(?::\d\d)?", " ", s))
    w = [
        x
        for x in w
        if x not in ("de", "del", "of", "st", "nd", "rd", "th", "г", "года")
    ]
    names = months(lang)
    for i in range(len(w) - 2):
        a, b, c = w[i : i + 3]
        if re.fullmatch(r"(?:19|20)\d{2}", c):
            if b in names and a.isdigit() and len(a) <= 2:
                found.add(valid(int(c), names[b], int(a)))
            if a in names and b.isdigit() and len(b) <= 2:
                found.add(valid(int(c), names[a], int(b)))
        if (
            re.fullmatch(r"(?:19|20)\d{2}", a)
            and b in names
            and c.isdigit()
            and len(c) <= 2
        ):
            found.add(valid(int(a), names[b], int(c)))
    return found - {None}


def day(values, lang):
    if isinstance(values, str):
        values = [values]
    vals = set()
    for x in values or []:
        vals.update(dates(x, lang))
    return next(iter(vals)) if len(vals) == 1 else None
