"""Small shared primitives. Inputs are data. Never interpret project code."""

import csv
import hashlib
import json
import math
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.6.0"
GIT_LIMIT = 180
ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "assets" / "kit-design"


def check(valid, message):
    if not valid:
        raise ValueError(message)


def stamp(value):
    check(
        isinstance(value, str) and re.search(r"(Z|[+-]\d\d:\d\d)$", value),
        "Timestamp needs a UTC offset",
    )
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def tag(value):
    check(
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+/:-]{0,119}", value),
        "Use short opaque identifiers",
    )
    return value


def label(value):
    check("/" not in tag(value), "Use opaque display labels without slashes")
    return value


def number(x):
    check(not isinstance(x, bool), "Boolean supplied as a number")
    v = float(x)
    check(math.isfinite(v) and 0 <= v <= 10**15, "Expected finite nonnegative number")
    return v


def count(v):
    check(
        type(v) is int or (isinstance(v, str) and re.fullmatch(r"\d{1,16}", v)),
        "Expected a nonnegative integer",
    )
    check(0 <= int(v) <= 10**15, "Count out of range")
    return int(v)


def strict(pairs):
    check(len(dict(pairs)) == len(pairs), "Duplicate JSON key")
    return dict(pairs)


def loads(src):
    return json.loads(
        src,
        object_pairs_hook=strict,
        parse_constant=lambda _: check(False, "Nonfinite value"),
    )


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(x):
    return json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def read(path):
    check(
        path.is_file() and path.stat().st_size <= 32 * 1024**2,
        "Provide a file up to 32 MiB",
    )
    return path.read_bytes()


def git(path, *args):
    """Read local Git data. No hooks, user configuration or network."""
    env = {
        "PATH": os.defpath,
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    p = subprocess.run(
        [
            "git",
            "--no-pager",
            "--no-replace-objects",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-C",
            str(path.resolve()),
            *args,
        ],
        env=env,
        capture_output=True,
        # Never caught on the way. A slow answer must not pass for a missing one.
        timeout=GIT_LIMIT,
    )
    check(
        p.returncode == 0 and len(p.stdout) <= 32 * 1024**2,
        "Cannot read a bounded local Git inventory",
    )
    return p.stdout


def csv_rows(raw):
    import io

    rdr = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    names = rdr.fieldnames
    check(
        names and all(names) and len(names) == len(set(names)),
        "Blank or duplicated column",
    )
    rows = list(rdr)
    check(
        rows and all(None not in row and None not in row.values() for row in rows),
        "Incomplete CSV",
    )
    return rows


def json_lines(raw):
    rows = []
    for i, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if line.strip():
            try:
                row = loads(line)
                check(isinstance(row, dict), "Expected object")
            except ValueError:
                raise ValueError(f"Invalid or duplicate fields on line {i}") from None
            rows.append(row)
    check(rows, "Empty event stream")
    return rows


def share(k, n):
    return {"k": k, "n": n, "ratio": k / n if n else None}


def subtotal(values):
    known = [q for q in values if q is not None]
    return {
        "known_sum": math.fsum(known) if known else None,
        "observed": len(known),
        "total": len(values),
    }


def duration_union(intervals):
    end = None
    seconds = 0
    for a, b in sorted(intervals):
        check(b >= a, "Invalid interval")
        if end is None or a >= end:
            seconds += (b - a).total_seconds()
        elif b > end:
            seconds += (b - end).total_seconds()
        end = max(end or b, b)
    return seconds if end is not None else None
