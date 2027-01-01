"""15 s client counters -> aggregate into the existing one-minute bucket."""
import re


def ingest(bucket, line):
    if not (line.startswith("ev=replica_first_") or line.startswith("ev=melee_npc ")):
        return False
    if len(line) >= 400 or not re.fullmatch(r"[a-zA-Z0-9_=. -]+", line):
        return False
    tokens = line.split()
    if any(t.count("=") != 1 for t in tokens):
        return False
    data = dict(t.split("=") for t in tokens)
    if len(data) != len(tokens):
        return False
    kind = data.pop("ev", "")
    if not re.fullmatch(r"\d{1,10}", data.pop("skipped", "0")):
        return False
    if kind == "melee_npc":
        prefix = "sync_npc_"
        keys = "peer npc stale unknown empty proposed hp_drop no_drop unread call_failed absent".split()
        if set(data) != set(keys) or any(not re.fullmatch(r"\d{1,6}", data[k]) for k in keys):
            return False
        values = {k:int(data[k]) for k in keys}
    elif kind in ("replica_first_ped", "replica_first_car"):
        prefix = "sync_first_" + kind.split("_")[-1] + "_"
        schema = dict(admit=5, bound=5, screen=5, coll=5, delay=4, at_screen=3, cap=1)
        if set(data) != set(schema) or data["cap"] not in ("0", "1"):
            return False
        groups = {}
        for k,size in schema.items():
            raw = data[k].split("_")
            if len(raw) != size or any(not re.fullmatch(r"\d{1,6}", x) for x in raw):
                return False
            groups[k] = list(map(int,raw))
        if not (sum(groups["screen"]) == sum(groups["delay"]) == sum(groups["at_screen"])):
            return False
        values = {k:sum(groups[k]) for k in ("admit","bound","screen","coll","cap")}
        values.update(zip(("near5","from5to10","from10to20","over20","unlocated"),groups["screen"]))
        values.update(zip(("ready","late","unknown"),groups["at_screen"]))
        values.update(zip(("under250","under1000","under3000","over3000"),groups["delay"]))
    else:
        return False
    values["reports"] = 1
    for k,v in values.items():
        bucket[prefix+k] = bucket.get(prefix+k,0)+v
    return True
