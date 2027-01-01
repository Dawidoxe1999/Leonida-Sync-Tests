"""Generates a separated preview. No service access, exports or uploads."""
import os, json, re, difflib, runpy, tempfile
from pathlib import Path
from events import ingest

ROOT=Path(__file__).resolve().parent
src=ROOT.parent
base=(src/'probe.py').read_text(encoding="utf-8")
code=(ROOT/'events.py').read_text(encoding='utf-8').split("import re\n",1)[1]
patched=base.replace("def new_bucket():",code+"\n\ndef new_bucket():").replace('    ev = v.get("ev")','    if ingest(b, m[2]):\n        return\n    ev = v.get("ev")')
assert patched.count('if ingest(b, m[2])')==1
(ROOT/'probe.py').write_bytes(patched.encode())
(ROOT/'probe.diff').write_bytes(''.join(difflib.unified_diff(base.splitlines(True),patched.splitlines(True),'a/probe.py','b/probe.py')).encode())

def preview(d):
    d.panels.clear()
    d.guide("Replica synchronization · experimental measurements",
      "Each one-minute window sums client observations. Missing data indicate that no complete report arrived. "
      "Several players can observe the same character. An in-view sample requires confirmation of visibility and screen position. "
      "It cannot confirm that the game rendered a frame or that the view was unobstructed.")
    def chart(title,x,y,stem,items,note):
        palette=[d.aqua,d.blue,d.amber,d.pink,d.violet,d.muted]
        d.chart(title,x,y,12,[(label,"leonida_sync_"+stem+"_"+key,palette[j]) for j,(label,key) in enumerate(items)],note)
    for i,(stem,name) in enumerate([("first_car","Vehicles"),("first_ped","Pedestrians")]):
        x=i*12
        chart(name+" · first in-view observation",x,4,stem,[
            ("Up to 5 m","near5"),("5–10 m","from5to10"),("10–20 m","from10to20"),
            ("Over 20 m","over20"),("Position unavailable","unlocated")],
            "Distance ranges are mutually exclusive. The client checks up to four replicas per frame in total. The first sample may come after the replica enters view.")
        chart(name+" · collision readiness at first observation",x,12,stem,[
            ("Loaded","ready"),("Unreadable","unknown"),("Unloaded","late")],
            "Terrain collision data around the object at the first in-view sample. Unavailable readings form a separate category.")
        chart(name+" · time to first observation",x,20,stem,[
            ("Under 250 ms","under250"),("250–999 ms","under1000"),("1–3 s","under3000"),("3 s or more","over3000")],
            "Time since the local client accepted the candidate. This includes time off screen, so network latency explains only part of the delay.")
        chart(name+" · replica creation stages",x,28,stem,[
            ("Candidate","admit"),("Bound","bound"),("In view","screen"),("Collision","coll"),("Tracking limit","cap")],
            "Stages may fall in different minutes. The limit series counts reports that exceeded the cap of 256 tracked objects.")
    chart("Swings · target classification",0,36,"npc",[
        ("Player","peer"),("Shared NPC","npc"),("Stale","stale"),("No mapping","unknown"),("No target","empty")],
        "Visual swing cues on the attacking client. The NPC identifier stays local.")
    chart("Hits · NPC owner readings",12,36,"npc",[
        ("Reported","proposed"),("HP dropped","hp_drop"),("No HP loss","no_drop"),
        ("Unreadable","unread"),("Call failed","call_failed"),("NPC unavailable","absent")],
        "Observer reports and outcomes from the client controlling the street NPC are independent. The client reads HP immediately. These counts cannot establish hit accuracy.")
    model=dict(d.dashboard,panels=d.panels,title="Leonida RP · replica diagnostics (local preview)",uid="leonida-replica-lab",links=[],version=1,
               description="Experimental client measurements for pedestrians, vehicles and melee combat.")
    (ROOT/'leonida-replica-lab.json').write_text(json.dumps(model,ensure_ascii=False,indent=2),encoding='utf-8')

with tempfile.TemporaryDirectory() as tmp:
    # Run the existing generator against a disposable output directory.
    import importlib.util
    path=Path(tmp)/'dashboard.py'
    path.write_bytes((src/'dashboard.py').read_bytes())
    spec=importlib.util.spec_from_file_location('offline_dashboard',path)
    d=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    preview(d)
