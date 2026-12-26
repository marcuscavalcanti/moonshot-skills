"""Read local JSONL telemetry from an explicitly selected export. Never replay messages."""

from collections import Counter
import hashlib
from common import check, count, loads, read, stamp, subtotal


def codex(usage):
    cache = (
        count(usage.get("cached_input_tokens", 0))
        if "cached_input_tokens" in usage
        else None
    )
    incoming = count(usage["input_tokens"])
    outgoing = count(usage["output_tokens"])
    check(cache is not None and cache <= incoming, "Inconsistent cache telemetry")
    return incoming, cache, outgoing


def extract(path):
    check(not path.is_symlink(), "Select a regular JSONL file or directory")
    files = sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    check(
        0 < len(files) <= 2048,
        "Use a file or up to 2048 directly contained JSONL files",
    )
    seen = set()
    requests = {}
    messages = {}
    sessions = set()
    counts = Counter()
    durations = []
    samples = {"codex": [], "claude": []}
    for file in files:
        check(
            file.suffix == ".jsonl" and not file.is_symlink(),
            "Use regular JSONL exports",
        )
        raw = read(file)
        sha = hashlib.sha256(raw).hexdigest()
        check(sha not in seen, "Repeated file in input")
        seen.add(sha)
        prev = None
        timestamps = []
        source = None
        header = None
        for line in raw.decode("utf-8-sig").splitlines():
            if not line.strip():
                continue
            record = loads(line)
            check(isinstance(record, dict), "Expected JSONL objects")
            kind = record.get("type")
            payload = record.get("payload") or {}
            if kind == "session_meta":
                check(
                    not header and isinstance(payload.get("id"), str) and payload["id"],
                    "Expected one session per Codex file",
                )
                header = payload["id"]
                check(header not in sessions, "Repeated Codex session")
                sessions.add(header)
            if kind == "event_msg" and payload.get("type") == "token_count":
                check(source in (None, "codex"), "Mixed session formats")
                source = "codex"
                usage = (payload.get("info") or {}).get("total_token_usage")
                if not usage:
                    counts["missing_usage"] += 1
                    continue
                values = codex(usage)
                if prev is not None:
                    check(
                        all(a <= b for a, b in zip(prev, values))
                        and values[0] - prev[0] >= values[1] - prev[1],
                        "Counter reset or inconsistent cache delta. Split sessions first",
                    )
                    if values == prev:
                        counts["repeated_snapshots"] += 1
                        continue
                prev = values
            elif kind == "assistant" and isinstance(record.get("message"), dict):
                check(source in (None, "claude"), "Mixed session formats")
                source = "claude"
                msg = record["message"]
                rid, mid = record.get("requestId"), msg.get("id")
                usage = msg.get("usage")
                if (
                    not usage
                    or not (rid or mid)
                    or "cache_creation_input_tokens" not in usage
                ):
                    counts["missing_usage"] += 1
                    continue
                check(
                    all(isinstance(x, str) and x for x in (rid, mid) if x is not None),
                    "Invalid Claude identity",
                )
                values = (
                    count(usage["input_tokens"]),
                    count(usage["cache_creation_input_tokens"]),
                    count(usage["output_tokens"]),
                )
                aliases = [
                    (store, key)
                    for store, key in ((requests, rid), (messages, mid))
                    if key
                ]
                found = {store[key] for store, key in aliases if key in store}
                check(len(found) <= 1, "Inconsistent Claude identities")
                if found:
                    identity, prior = found.pop()
                    check(prior == values, "Ambiguous repeated Claude request")
                    counts["repeated_snapshots"] += 1
                else:
                    identity = len(samples["claude"])
                    samples["claude"].append(sum(values))
                for store, key in aliases:
                    store[key] = (identity, values)
            else:
                continue
            if record.get("timestamp"):
                timestamps.append(stamp(record["timestamp"]))
        check(source, "No recognized telemetry in file")
        counts[source] += 1
        if source == "codex":
            check(header, "Codex telemetry requires a session header")
            if prev is not None:
                samples["codex"].append(prev[0] - prev[1] + prev[2])
        if len(timestamps) > 1:
            durations.append((max(timestamps) - min(timestamps)).total_seconds())
    data = dict(
        files=len(files),
        codex_files=counts["codex"],
        claude_files=counts["claude"],
        codex_last_per_file=subtotal(samples["codex"]),
        claude_distinct_requests=subtotal(samples["claude"]),
        repeated_snapshots=counts["repeated_snapshots"],
        usage_gaps=counts["missing_usage"],
        timed_files=len(durations),
        span_s=sum(durations) if durations else None,
    )
    return hashlib.sha256("".join(sorted(seen)).encode()).hexdigest(), data
