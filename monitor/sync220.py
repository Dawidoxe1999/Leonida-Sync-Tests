"""Read authorized, per-minute FasterMP diagnostics exports. No network client or listener."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time

# f79d0d65, crates/larp-net/src/sync_health.rs and mods/sixm/src/diagnostics/delivery.rs.
# These are disjoint interval deltas. Never add cumulative session/crash totals here.
MOTION = ("foot", "idle", "vehicle")
STAGES = ("sender", "ingress", "host_queue", "command", "client_queue", "render", "rtt")
VEHICLE = (
    "missing", "model_mismatch", "seat_unread", "occupied", "empty", "confirmed",
    "owner_change", "epoch_change", "epoch_mismatch", "model_pending", "collision_pending",
    "stream_pending", "entry_animation", "ambiguous", "driver_wait", "passenger_wait",
)
LIMIT = 1024 * 1024
MAX_REPORTS = 256
PEAKS = {9, *range(18, 37, 3)}
PREFIX = "sync220_"


def source():
    data = Path(os.environ.get("LEONIDA_DATA", Path(os.getenv("LOCALAPPDATA", Path.home()/".local/share"))/"LeonidaMonitor"))
    return Path(os.environ.get("LEONIDA_SYNC220_FILE", data/"sync220.json"))


def require(condition):
    if not condition:
        raise ValueError("Invalid sync interval or export")


def vector(x, n):
    require(type(x) is list and len(x) == n and all(type(v) is int and 0 <= v <= 0xffffffff for v in x))


def validate(row):
    require(type(row) is list and len(row) == 2)
    header, f = row
    vector(header, 8)
    vector(f, 64)
    build, platform, host, evidence, runner, seconds, kind, schema = header
    require(schema == 1 and 1 <= build <= 99999 and platform in (1, 2))
    require((host == evidence == 0) or (1 <= host <= 99999 and evidence in (1, 2)))
    require(1 <= seconds <= 604800 and kind in (0, 1))
    require(all(f[i+1] <= f[i] for i in (0, 2, 4)))
    require(not any(f[37:40]) and not any(f[56:]) and f[9] <= 60000)
    require(f[9] >= 1000 if f[8] else f[9] == 0)
    for i in range(16, 37, 3):
        n, total, peak = f[i:i+3]
        require(peak <= 60000 and peak <= total <= n * peak)
    return header, f


def aggregate(reports):
    require(type(reports) is list and len(reports) <= MAX_REPORTS)
    if not reports:
        return {"status": 4, "reports": 0}
    totals = [0] * 64
    out = dict(status=1, reports=len(reports), final=0, host_reports=0, unknown_host=0, seconds=0)
    for row in reports:
        h, f = validate(row)
        out["final"] += h[6]
        out["seconds"] += h[5]
        out["unknown_host"] += int(h[3] == 0)
        out["host_reports"] += int(bool(f[16] or f[19] or f[22]))
        for i, v in enumerate(f):
            totals[i] = max(totals[i], v) if i in PEAKS else totals[i] + v
    for i, k in enumerate(MOTION):
        out[k+"_samples"], out[k+"_stale"] = totals[2*i:2*i+2]
    for i, k in enumerate(("inactive", "unclassified", "gap_running", "gap_max_ms",
                           "gap_loading", "gap_stopped", "gap_unknown", "frames_running",
                           "frames_loading", "frames_other"), 6):
        if i != 9 or totals[8]:
            out[k] = totals[i]
    for j, k in enumerate(STAGES):
        i = 16 + 3*j
        n, total, peak = totals[i:i+3]
        out[k+"_samples"] = n
        if n:
            out[k+"_mean_ms"] = total / n
            out[k+"_max_ms"] = peak
    out.update({"car_"+k: totals[40+i] for i,k in enumerate(VEHICLE)})
    return out


def read_limited(file):
    with file.open("rb") as stream:
        raw = stream.read(LIMIT+1)
    require(len(raw) <= LIMIT)
    return raw.decode("utf-8-sig")


def parse(raw):
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs))
        return dict(pairs)
    return json.loads(raw, object_pairs_hook=unique)


def metrics(path=None, now=None):
    """Emit the last completed UTC minute once per scrape, as gauges."""
    now = int(time.time() if now is None else now)
    try:
        data = parse(read_limited(path or source()))
        require(type(data) is dict and set(data) == {"end", "reports"})
        end = data["end"]
        require(type(end) is int and end > 0 and end % 60 == 0 and end <= now)
        if end != now // 60 * 60:
            out = {"status": 2, "age_seconds": min(now-end, 604800)}
        else:
            out = aggregate(data["reports"])
            out["age_seconds"] = now-end
            out["end_seconds"] = end
    except FileNotFoundError:
        out = {"status": 0}
    except (OSError, ValueError, RecursionError):
        out = {"status": 3}
    return {PREFIX + k: v for k,v in out.items()}


def install(infile, end, destination=None, now=None):
    """Import an authoritative set, one JSON payload per line. Never append retries."""
    require(end == int(time.time() if now is None else now) // 60 * 60 and end > 0)
    rows = [parse(line) for line in read_limited(infile).splitlines() if line.strip()]
    summary = aggregate(rows)
    raw = json.dumps(dict(end=end, reports=rows), separators=(",", ":")).encode()
    require(len(raw) <= LIMIT)
    dest = destination or source()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as t:
        temp = Path(t.name)
        t.write(raw)
    try:
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    return summary["reports"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Publish one complete, approved minute of diagnostic intervals")
    p.add_argument("input",type=Path,help="UTF-8 NDJSON, one numeric report per line")
    p.add_argument("--end",type=int,required=True,help="UTC Unix end of the last complete minute")
    args = p.parse_args()
    try:
        print("Reports imported", install(args.input,args.end))
    except (OSError, ValueError, RecursionError):
        p.error("Invalid or unavailable export. Verify the time window, schema and limits.")
