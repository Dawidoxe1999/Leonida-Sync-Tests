"""Offline collector state, with no network transport."""
from pathlib import Path
import time
from probe import stage_minutes
from sync220 import metrics as interval_metrics
ROOT = Path(__file__).resolve().parent

class State:
    def __init__(self):
        self.run = "init"
        self.since = 0
        self.last = {}
        self.info = {}
        self.prev = {}
        self.metrics = {}
        self.ok = 0
        self.errors = 0
        self.last_ok = 0
        self.counters = {}

    def update(self, d):
        s = d["system"]
        if self.run != d["run"]:
            self.last, self.info, self.prev = {}, {}, {}
            self.counters = {}
        self.run = d["run"]
        if not s["service_up"]:
            self.last,self.info = {},{}
            self.counters = {}
            self.run="init"
        for key in ("build","resources"):
            if key in s:
                self.info[key] = s[key]
        if d["buckets"]:
            self.counters = stage_minutes(d,self.counters)
            self.last = d["buckets"][str(d["end"])]
        self.since = d["end"]
        if self.prev:
            dt = s["cpu_total_ticks"] - self.prev["cpu_total_ticks"]
            if dt>0:
                s["cpu_percent"] = max(0,min(100,100*(s["cpu_busy_ticks"]-self.prev["cpu_busy_ticks"])/dt))
            dt = s["sample_seconds"] - self.prev["sample_seconds"]
            if dt>0 and "app_cpu_seconds" in s and "app_cpu_seconds" in self.prev:
                s["app_cpu_percent"] = max(0,100*(s["app_cpu_seconds"]-self.prev["app_cpu_seconds"])/dt/s["cpu_count"])
        self.prev = s
        self.metrics = s | self.info | self.last
        if self.last:
            self.metrics["window_end_seconds"] = self.since
        self.last_ok = int(time.time())
        self.ok = 1

    def render(self):
        fresh = int(self.ok and time.time()-self.last_ok < 75)
        out = {"collector_ok":fresh,"collector_last_success":self.last_ok,"collector_errors":self.errors}
        if fresh:
            out.update(self.metrics)
        # Local interval exports have an independent clock and availability.
        out.update(interval_metrics())
        return "".join(f"leonida_{k} {v}\n" for k,v in sorted(out.items())).encode()

