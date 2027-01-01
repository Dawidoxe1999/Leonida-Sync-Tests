"""Offline event parsing and aggregation."""
import collections, json, re, statistics
SCENE = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[xel_core\] \[scene\] #\d+ (.{1,400})$")
HEALTH = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[xel_core\] \[xlhealth\] healthy=([01]) waiting=(\d{1,10}) lost=(\d{1,10}) rev=(\d{1,8})$")
PREFIX = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[stats\] STATS from=(\d+) (.*)")
DB = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[xel_core\] database: (GAVE UP|CAN'T SAVE|a save failed|.*can't be saved as it is)")
COUNT = ("player_gaps", "player_jumps", "ambient_gaps", "traffic_stalls",
         "vehicle_recoveries", "low_fps", "db_abandoned", "db_errors",
         "hp_loss", "hp_network", "snapshots", "long_frames", "seat_stuck",
         "title_crash", "joins", "jump_max", "stats_samples",
         "skin_failed", "skin_on_foot_error", "skin_changed", "spawn_done", "spawn_blocked",
         "spawn_assembled", "spawn_fallback")
CATEGORIES = ("foot", "parked", "moving")
SYNC = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[lrp_sync_diag\] \[sync(Road|View|Fight|Range|Pop|Api|Reject)\] (.{1,450})$")
STREET_RETRY = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[xel_core\] \[street\] retry failed[ \t]+\d+$")
STAGE_KEYS = {
    'Replica': 'retry repeatGap clear checks confirmed retired refused'.split(),
    'Action': 'aimLate aimStillMissing aimEnded aimTurn attempt native unknown paired noImpact large'.split(),
}
STAGE_START = re.compile(r"^(?:\d\d:\d\d:\d\d )?lrp_sync_diag \d+\.\d+\.\d+ (?:re)?started: \d+ server, \d+ client scripts?$")
STAGE_LINE = re.compile(r"^(?:\d\d:\d\d:\d\d )?\[lrp_sync_diag\] \[sync(Replica|Action)\] (.{1,350})$")


def snapshot_event(msg):
    if STAGE_START.fullmatch(msg):
        return ["start"]
    m=STAGE_LINE.fullmatch(msg)
    if not m:
        return None
    fields=m[2].split(" ")
    names=STAGE_KEYS[m[1]]
    if len(fields)!=len(names):
        return None
    v={}
    for field in fields:
        k,_,s=field.partition('=')
        if k not in names or k in v or not re.fullmatch('[0-9]{1,10}',s):
            return None
        v[k]=int(s)
    if m[1]=="Replica":
        if not (v['retired']+v['refused']==v['confirmed']<=v['checks']<=v['repeatGap']
                and v['repeatGap']+v['clear']<=v['retry']):
            return None
    elif v['paired']+v['noImpact']>v['attempt'] or v['native']+v['unknown']>v['attempt']:
        return None
    return [m[1],*[v[k] for k in names]]


def stage_minutes(data, prior=None):
    """Translate sparse, cumulative resource snapshots into increments in report minutes."""
    state=dict(prior or {})
    buckets=data['buckets']
    if not buckets:
        return state
    times=sorted(map(int,buckets))
    if state.get('run')!=data['run'] or state.get('end')!=times[0]-60:
        state={}
        for item in data.get("seeds",[]):
            state[item[0]]=item[1:]
    for ts in times:
        row=buckets[str(ts)]
        added={k:[0]*len(names) for k,names in STAGE_KEYS.items()}
        invalid=set()
        for event in data.get('stages',{}).get(str(ts),[]):
            kind,*curr=event
            if kind in ('start','overflow'):
                state={}
                invalid.update(STAGE_KEYS)
                continue
            prev=state.get(kind)
            if prev is None or any(a<b for a,b in zip(curr,prev)):
                # First sighting, reset or session change. Never charge old totals to this minute.
                invalid.add(kind)
            else:
                for i,(a,b) in enumerate(zip(curr,prev)):
                    added[kind][i]+=a-b
            state[kind]=curr
        if not row.get("sync_range_batches") or not row.get("sync_api_batches"):
            state={}
            continue
        for kind,names in STAGE_KEYS.items():
            if kind in state and kind not in invalid:
                for k,v in zip(names,added[kind]):
                    row['sync_'+kind.lower()+'_'+k.lower()]=v
    state.update(run=data['run'],end=times[-1])
    return state


FIELDS = {
    'Range': 'nearN nearGot nearGap midN midGot midGap farN farGot farGap capped during'.split(),
    'Pop': 'samples close shown waitTwo lostNear gone offTarget scored capped'.split(),
    'Api': 'clients bridge nearby camera'.split(),
    'Road': 'asked timeout invalid unavailable unbound shared driver near frame foot footFrame same level far stuck maxDm relief holds skipped'.split(),
    'View': 'aim missing unknown pairs glass bits doors body settled handoffs'.split(),
}


def collect_sync(bucket, kind, message):
    # Only whitelist counters from the resource. No labels from client data.
    if kind=='Reject':
        m=re.fullmatch(r'reason=(object_)?xel_unknown count=(\d{1,6})',message)
        if m:
            name='sync_unknown_object' if m[1] else 'sync_unknown_player'
            bucket[name]=bucket.get(name,0)+int(m[2])
        return
    if kind == 'Fight':
        data = dict(re.findall(r'\b(\w+)=([-\w.]+)', message))
        if data.get('weapon') not in ('bare','other','unknown'):
            return
        bucket['sync_impacts'] = bucket.get('sync_impacts',0)+1
        try:
            hp,ap,low,armour,ms = [int(data[k]) for k in ('hpBefore','armourBefore','lowestHp','lowestArmour','afterMs')]
        except (ValueError, KeyError):
            return
        if data.get('nearDeny')!='-' or data.get('overlap')!='false' or min(hp,ap,low,armour)<0 or not 500<=ms<=1100:
            return
        bucket['sync_clean'] = bucket.get('sync_clean',0)+1
        bucket['sync_no_loss'] = bucket.get('sync_no_loss',0)+int(low>=hp and armour>=ap)
        if data['weapon']=='bare' and max(hp,low)<=10000:
            bucket['sync_bare_events']=bucket.get('sync_bare_events',0)+1
            bucket['sync_bare_deaths']=bucket.get('sync_bare_deaths',0)+int(hp>0 and low==0)
            bucket['sync_bare_peak']=max(bucket.get('sync_bare_peak',0),hp-low)
        return
    fields = FIELDS[kind]
    if not re.fullmatch(r'period=15(?: [A-Za-z]+=[0-9]{1,7})+',message):
        return
    nums = {k:int(v) for k,v in re.findall(r'([A-Za-z]+)=(\d+)',message)}
    if len(nums)!=message.count('=') or set(nums)!=set(fields+(['density'] if kind=='Road' else [])+['period']):
        return
    if kind=='Road':
        if nums['density']>100 or nums['maxDm']>2500:
            return
        bucket['sync_density']=nums['density']
        if nums['same']:
            bucket['sync_peak_m']=max(bucket.get('sync_peak_m',0),nums['maxDm']/10)
    elif kind=='View' and (nums['missing']>nums['aim'] or nums['glass']>nums['pairs']):
        return
    elif kind=='Api' and max(nums['camera'],nums['bridge'],nums['nearby'])>nums['clients']:
        return
    elif kind=='Pop' and (max(nums['close'],nums['waitTwo'])>nums['shown'] or nums['offTarget']>nums['scored'] or nums['lostNear']>nums['gone']):
        return
    key='sync_'+kind.lower()+'_batches'
    bucket[key]=bucket.get(key,0)+1
    for k in fields:
        if k=='maxDm':
            continue
        name=('sync_'+kind.lower()+'_' if kind in ('Api','Pop','Range') else 'sync_')+k.lower()
        bucket[name]=nums[k] if kind=='Api' else bucket.get(name,0)+nums[k]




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


def new_bucket():
    return dict.fromkeys(COUNT, 0) | {"_peers": set(), "_ping": []}


def add(b, msg):
    if STREET_RETRY.fullmatch(msg):
        b['sync_street_retry']=b.get('sync_street_retry',0)+1
        return
    sync = SYNC.fullmatch(msg)
    if sync:
        collect_sync(b,*sync.groups())
        return
    scene = SCENE.fullmatch(msg)
    if scene:
        line = scene[1]
        b["spawn_done"] += int(bool(re.search(r"(?:^|; )spawn \d+ done(?:; |$)", line)))
        b["spawn_blocked"] += int("LC2 spawn blocked: landing not confirmed" in line)
        b["spawn_assembled"] += int("LC2 spawn assembled=true" in line)
        b["spawn_fallback"] += int("LC2 spawn assembled=false" in line)
        return
    health = HEALTH.fullmatch(msg)
    if health:
        ok, waiting, lost, rev = map(int, health.groups())
        b["xel_healthy"] = min(b.get("xel_healthy", 1), ok)
        b["xel_waiting"] = max(b.get("xel_waiting", 0), waiting)
        b["xel_lost"] = max(b.get("xel_lost", 0), lost)
        b["xel_rev"] = rev
        return
    db = DB.match(msg)
    if db:
        b["db_errors"] += 1
        b["db_abandoned"] += int(db[1] == "GAVE UP")
        return
    m = PREFIX.match(msg)
    if not m:
        return
    b["_peers"].add(m[1])
    b["stats_samples"] += 1
    v = dict(re.findall(r"(\w+)=([\w.-]+)", m[2]))

    def num(key):
        raw = v.get(key, "")
        return float(raw) if re.fullmatch(r"\d{1,11}(?:\.\d{1,8})?", raw) else None

    if ingest(b, m[2]):
        return
    ev = v.get("ev")
    if ev=='veh_trace' and v.get('role') in ('traffic','npc') and (num('scored') or 0)>=20:
        # Compare body and sampler in the same report. Never replace missing
        # distances by zero. No per-vehicle or per-client labels.
        err,top,tgt,away,actual,owner=map(num,('err_p95','err_max','tgt_p95','away_m','actual_mps','owner_mps'))
        if None not in (err,top,tgt) and err<=top<=2000 and tgt<=2000:
            b['sync_trace_windows']=b.get('sync_trace_windows',0)+1
            b['sync_trace_peak']=max(b.get('sync_trace_peak',0),top)
            b['sync_trace_p95_peak']=max(b.get('sync_trace_p95_peak',0),err)
            b['sync_target_p95_peak']=max(b.get('sync_target_p95_peak',0),tgt)
            if away is not None and away<=80:
                b['sync_trace_near_peak']=max(b.get('sync_trace_near_peak',0),top)
            b['sync_body_behind']=b.get('sync_body_behind',0)+int(err>=12 and tgt<=1)
            if actual is not None and owner is not None and actual<=150 and owner<=150:
                b['sync_still_trace']=b.get('sync_still_trace',0)+int(actual<1 and owner>=5 and err>=12)
    if ev=='traffic_burst_end':
        before,after,travel=map(num,('gap_before_m','gap_after_m','travel_m'))
        if None not in (before,after,travel) and max(before,after,travel)<=2000:
            for name,test in [('ends',True),('better',after<before),('worse_still',after>before and travel<0.5)]:
                b['sync_burst_'+name]=b.get('sync_burst_'+name,0)+int(test)
    if ev=='vehicle_carry_end' and v.get('src') in ('ambient_shared','npc_copy'):
        read,owner=map(num,('read_mps','owner_mps'))
        if None not in (read,owner) and read<=150 and 5<=owner<=150:
            b['sync_carry_ends']=b.get('sync_carry_ends',0)+1
            b['sync_carry_still']=b.get('sync_carry_still',0)+int(read<1)
    if ev=='rider_lifted':
        b['sync_rider_lifted']=b.get('sync_rider_lifted',0)+1
    if ev in ('traffic_stall','vehicle_recover') and v.get('src') in ('ambient_shared','npc_copy') and v.get('why')!='flight':
        name = 'sync_stall_' + v['src']
        if ev=='traffic_stall':
            b[name] = b.get(name,0)+1
            b.setdefault('_stall_sources',collections.Counter())[m[1]]+=1
            if v.get('kick_gate'):
                for key in ('sent','forward','path_car','collision','ahead'):
                    name='sync_gate_kick_'+key
                    b[name]=b.get(name,0)+int(v['kick_gate']==key)
            dist=num('gap_m')
            if dist is not None and dist<=2000:
                b['sync_stall_peak']=max(b.get('sync_stall_peak',0),dist)
        else:
            b['sync_persistent']=b.get('sync_persistent',0)+int(v.get('why')=='persistent')
            error=num('err_m')
            if error is not None and error<=2000:
                b['sync_recovery_m']=max(b.get('sync_recovery_m',0),error)
    if ev in ('vehicle_window','pedspawn'):
        keys = ('gate_budget','gate_site','requested','timed_out') if ev=='vehicle_window' else ('deferred_ticks','matched','begin','discover_timeout')
        for field in keys:
            value=num(field)
            if value is not None and value<=1000000:
                name='sync_'+field
                b[name]=b.get(name,0)+int(value)
    if ev == "gap":
        if v.get("src") == "player":
            leap = num("leap_m") or 0
            b["player_gaps"] += 1
            b["player_jumps"] += int(leap > 0)
            b["jump_max"] = max(b["jump_max"], leap)
        elif v.get("src") == "ambient_shared":
            b["ambient_gaps"] += 1
    elif ev == "population_coverage":
        for key in CATEGORIES:
            ready, expected = num(key + "_ready"), num(key + "_expected")
            if expected and ready is not None:
                b[key + "_checks"] = b.get(key + "_checks", 0) + 1
                b[key + "_short"] = b.get(key + "_short", 0) + int(ready < expected)
    elif ev == "skin_make_failed":
        b["skin_failed"] += 1
        b["skin_on_foot_error"] += int(v.get("why") == "not_on_foot")
    elif ev == "skin_changed":
        b["skin_changed"] += 1
    elif ev == "local_hp_loss":
        b["hp_loss"] += 1
        b["hp_network"] += int(v.get("network_impact_since_sample") == "1")
    elif ev in ("traffic_stall", "vehicle_recover", "low_fps", "seat_stuck", "title_crash", "join"):
        b[{"traffic_stall":"traffic_stalls", "vehicle_recover":"vehicle_recoveries",
           "join":"joins"}.get(ev, ev)] += 1
    elif not ev and "peer" in v and num("frames") is not None:
        b["snapshots"] += 1
        frames,late,got,gap,frame,wait=map(num,('frames','late','got','lost','frame_max_ms','wait_max_ms'))
        if None not in (frames,late,got,gap) and 0<=late<=frames<=20000 and 0<=got<=1000 and 0<=gap<=1000:
            for name,val in [('frames',frames),('late',late),('got',got),('seq_gap',gap)]:
                b['sync_net_'+name]=b.get('sync_net_'+name,0)+val
            for name,val in [('frame250',frame),('wait250',wait)]:
                if val is not None:
                    b['sync_'+name]=b.get('sync_'+name,0)+int(val>=250)
        if num("rtt_ms") is not None:
            b["_ping"].append(num("rtt_ms"))
        for key in ("wait_max_ms", "frame_max_ms", "lost", "late"):
            val = num(key)
            if val is not None:
                b[key] = max(b.get(key, 0), val)
        b["long_frames"] += int((num("frame_max_ms") or 0) >= 1000)


def finish(b):
    sources=b.pop('_stall_sources',{})
    if sources:
        b['sync_top_stalls']=max(sources.values())
        b['sync_stall_sources']=len(sources)
    if b.get('sync_range_batches'):
        for k in ('unknown_object','unknown_player','street_retry'):
            b.setdefault('sync_'+k,0)
    if b.get('stats_samples'):
        b.setdefault('sync_rider_lifted',0)
    if b.get('sync_view_batches'):
        for key in ('impacts','clean','no_loss','bare_events','bare_deaths'):
            b.setdefault('sync_'+key,0)
    if b['stats_samples']:
        for key in ('stall_ambient_shared','stall_npc_copy','persistent','top_stalls','stall_sources'):
            b.setdefault('sync_'+key,0)
    b["reporters"] = len(b.pop("_peers"))
    p = b.pop("_ping")
    if p:
        b["ping_ms"] = statistics.median(p)
    return b


def roster_count(line):
    data = json.loads(re.sub(r"^\d\d:\d\d:\d\d ", "", line))
    if isinstance(data, dict) and data.get("sixm_status") == 1 and isinstance(data.get("players"), list):
        return len(data["players"])


