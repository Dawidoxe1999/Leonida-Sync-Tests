"""Generate a provisioned, portable Grafana dashboard, no custom plugins."""
import json
from pathlib import Path

ds = {"type":"prometheus","uid":"leonida-prom"}
panels=[]
aqua="#42D6C1"
blue="#64A9FF"
amber="#FFB454"
pink="#FF737D"
violet="#AD9CFF"
green="#69DB90"
muted="#98A7BC"


def add(kind, title, x,y,w,h, desc="", **config):
    p=dict(id=len(panels)+1,type=kind,title=title,gridPos=dict(x=x,y=y,w=w,h=h),description=desc)
    p.update(config)
    panels.append(p)


def row(title,y):
    add("row",title,0,y,24,1,collapsed=False,panels=[])


def query(i,expr,label,instant=False):
    return dict(refId=chr(65+i),expr=expr,datasource=ds,legendFormat=label,editorMode="code",
                instant=instant,range=not instant,format="time_series")


def stat(title,x,y,expr,desc="",unit="short",dec=0,steps=None,maps=None,w=4):
    d=dict(unit=unit,decimals=dec,noValue="—",color=dict(mode="thresholds"),
           thresholds=dict(mode="absolute",steps=[dict(value=n,color=c) for n,c in (steps or [(None,aqua)])]))
    if maps:
        d["mappings"]=[dict(type="value",options={str(k):dict(text=t,color=c,index=k) for k,(t,c) in maps.items()})]
    add("stat",title,x,y,w,3,desc,datasource=ds,targets=[query(0,expr,title,True)],
        fieldConfig=dict(defaults=d,overrides=[]),options=dict(reduceOptions=dict(calcs=["lastNotNull"],fields="",values=False),
        orientation="horizontal",textMode="value",colorMode="value",graphMode="none",justifyMode="center",wideLayout=True))


def chart(title,x,y,w,series,desc="",unit="short",h=8,dec=0,top=None,bars=False,log=False):
    custom=dict(drawStyle="bars" if bars else "line",lineInterpolation="stepAfter" if bars else "linear",
                lineWidth=1 if bars else 2,fillOpacity=78 if bars else 13,showPoints="never",spanNulls=False,
                axisPlacement="auto",axisColorMode="text",gradientMode="opacity",stacking=dict(mode="none",group="A"),
                scaleDistribution=dict(type="symlog",log=10,linearThreshold=1) if log else dict(type="linear"))
    d=dict(unit=unit,decimals=dec,min=0,custom=custom)
    if top:
        d["max"]=top
    overrides=[dict(matcher=dict(id="byFrameRefID",options=chr(65+i)),properties=[
        dict(id="color",value=dict(mode="fixed",fixedColor=c))]) for i,(_,_,c) in enumerate(series)]
    add("timeseries",title,x,y,w,h,desc,datasource=ds,fieldConfig=dict(defaults=d,overrides=overrides),
        targets=[query(i,expr,label) for i,(label,expr,c) in enumerate(series)],
        options=dict(tooltip=dict(mode="multi",sort="desc"),legend=dict(showLegend=True,placement="bottom",
        displayMode="list",calcs=["max"] if len(series)<3 else [])))


def peak(k):
    return "max_over_time(leonida_"+k+"[$__range])"


risk=[(None,green),(1,amber),(5,pink)]
row("01    /    Server status     ·     now",0)
stat("Leonida RP",0,1,"leonida_service_up or on() vector(2)","Current status of the Leonida RP service on the VPS.",maps={
    0:("Stopped",pink),1:("Running",green),2:("No data",muted)})
stat("VPS collection",4,1,"leonida_collector_ok or on() vector(0)","Shows whether the collector connected to the VPS and retrieved data. Updates every 30 seconds.",
     maps={0:("Failed",pink),1:("Active",aqua)})
stat("Online",8,1,"leonida_players_online","Connected players reported by the FasterMP server every 30 seconds. A dash means the roster was unavailable.",steps=[(None,blue)])
stat("Median RTT",12,1,"leonida_ping_ms","Median round-trip time reported by clients during the last complete minute. A dash means no measurement was available.","ms",0,[(None,aqua),(80,amber),(150,pink)])
stat("FasterMP  ·  build",16,1,"leonida_build",steps=[(None,violet)])
stat("Resources at startup",20,1,"leonida_resources","Resource count from the service startup log. Excludes later reloads.",steps=[(None,blue)])
row("02    /    Synchronization     ·     peaks over the selected time range",5)
stat("Largest position jump",0,6,peak("jump_max"),"Maximum leap_m for src=player. May include driving and intentional teleports.","lengthm",0,[(None,aqua),(5,amber),(15,pink)])
stat("Longest frame",4,6,peak("frame_max_ms"),"Longest frame reported by peers, including periods when the game was paused or minimized.","ms",0,[(None,aqua),(100,amber),(1000,pink)])
stat("Data wait time",8,6,peak("wait_max_ms"),"Highest reported wait_max_ms. This can include delays beyond network latency.","ms",0,[(None,aqua),(200,amber),(1000,pink)])
stat("Traffic stalls / min",12,6,peak("traffic_stalls"),"Peak number of traffic_stall entries in a single minute. Multiple entries may refer to the same vehicle.",steps=risk)
stat("Vehicle recoveries / min",16,6,peak("vehicle_recoveries"),"Peak number of vehicle_recover entries in a single minute.",steps=risk)
stat("XEL  ·  GAVE UP / min",20,6,peak("db_abandoned"),"Peak number of GAVE UP messages in a single minute. One rejected transaction can generate multiple entries.",steps=[(None,green),(1,pink)])
chart("Player position   /   gaps and jumps",0,10,12,[("Gaps", "leonida_player_gaps",blue),("Gaps with jumps", "leonida_player_jumps",pink)],"Per-minute gap events for src=player. Ambient traffic appears in a separate chart.")
chart("Frame and wait times   /   per-minute peaks",12,10,12,[("Frame","leonida_frame_max_ms",amber),("Wait time","leonida_wait_max_ms",violet)],"Per-minute peaks on a symmetric logarithmic scale. Compare spikes with ping and game pauses.","ms",log=True)
chart("Client RTT",0,18,8,[("Median","leonida_ping_ms and (leonida_snapshots > 0)",aqua)],"Median round-trip time reported by players each minute.","ms")
chart("Position jumps   /   distance",8,18,8,[("Jump","leonida_jump_max",pink)],"Largest position jump reported each minute.","lengthm",bars=True)
chart("Health loss reports",16,18,8,[("HP loss","leonida_hp_loss",amber),("With network impact flag","leonida_hp_network",blue)],"All local_hp_loss entries and the subset with network_impact_since_sample=1. These reports cannot establish the number of hits.")
row("03    /    Traffic and NPCs",26)
chart("Traffic simulation   /   entries per minute",0,27,12,[("Stalls","leonida_traffic_stalls",amber),("Vehicle recoveries","leonida_vehicle_recoveries",blue),("Ambient traffic gaps","leonida_ambient_gaps",violet)],"Multiple clients may report the same object.")
chart("Incomplete NPC visibility",12,27,12,[(label,"100 * leonida_"+k+"_short / leonida_"+k+"_checks and (leonida_stats_samples > 0)",c) for k,label,c in [("parked","Parked vehicles",amber),("moving","Moving vehicles",blue),("foot","Pedestrians",aqua)]],"Percentage of population_coverage samples where ready < expected, excluding samples with expected = 0. This measures how often coverage falls short, regardless of how many NPCs are missing.","percent",top=100)
chart("Clients sending reports",0,35,8,[("Clients","leonida_reporters",aqua)],"Unique STATS senders per complete minute.")
chart("Network   /   highest reported values",8,35,8,[("Lost","leonida_lost",pink),("Late","leonida_late",amber)],"Raw lost and late values. These do not represent packet loss percentages.")
chart("Frame performance and vehicle seats",16,35,8,[("Frame ≥ 1 s","leonida_long_frames",violet),("Stuck seat","leonida_seat_stuck",amber),("Low FPS","leonida_low_fps",pink)],"Reports per minute.")
row("04    /    XEL and infrastructure     ·     current status",43)
stat("Server uptime",0,44,"leonida_uptime_seconds",unit="s",steps=[(None,blue)])
stat("VPS CPU",4,44,"leonida_cpu_percent",unit="percent",dec=1,steps=[(None,green),(75,amber),(90,pink)])
stat("VPS RAM",8,44,"100*leonida_ram_used_bytes/leonida_ram_bytes",unit="percent",dec=1,steps=[(None,aqua),(80,amber),(90,pink)])
stat("Free disk space",12,44,"leonida_free_bytes",unit="bytes",dec=1,steps=[(None,pink),(2147483648,amber),(5368709120,aqua)])
stat("Sample age",16,44,"time()-leonida_collector_last_success","Time since the last successful collection. Log entries are grouped by complete minute.","s",steps=[(None,green),(60,amber),(90,pink)])
stat("Firing alerts",20,44,'count(ALERTS{alertstate="firing"}) or vector(0)',"See the Alerts tab in local Prometheus for details. Notifications are disabled.",steps=risk)
chart("XEL   /   write errors per minute",0,48,12,[("All error entries","leonida_db_errors",amber),("GAVE UP","leonida_db_abandoned",pink)],"Counts log entries independently of the Db.lost counter. If errors increase, check /xel before restarting.")
chart("CPU   /   share of total VPS capacity",12,48,12,[("VPS","leonida_cpu_percent",blue),("Leonida","leonida_app_cpu_percent",aqua)],"CPU usage since the monitor started.","percent",dec=1)
chart("Memory usage",0,56,12,[("Total VPS usage","leonida_ram_used_bytes",blue),("Game service","leonida_app_ram_bytes",aqua)],unit="bytes",dec=1)
chart("Disk   /   free space",12,56,12,[("Free","leonida_free_bytes",violet)],unit="bytes",dec=2)
add("text","Data sources and limitations",0,64,24,4,options=dict(mode="markdown",content="**Leonida RP** · The collector polls the VPS every 30 seconds. Client and XEL reports cover the last complete minute. A dash indicates a missing sample. The number of reporting clients can differ from the number of logged-in players. Hardware metrics begin when the monitor starts. Earlier data comes only from the current service log."))
short_labels={"VPS collection":"Collector","Reporting clients":"Clients","Median RTT":"RTT p50",
              "FasterMP  ·  build":"Build","Resources at startup":"Resources","Largest position jump":"Jump",
              "Longest frame":"Frame","Data wait time":"Wait","Traffic stalls / min":"Stalls",
              "Vehicle recoveries / min":"Recoveries","XEL  ·  GAVE UP / min":"XEL/min",
              "Free disk space":"Free disk","Firing alerts":"Alerts"}
row("05    /    XEL storage     ·     last complete minute",68)
stat("Write health",0,69,"leonida_xel_healthy","Worst health in the minute. A dash means no sample.",maps={0:("Error",pink),1:("Healthy",green)},w=6)
stat("Write queue",6,69,"leonida_xel_waiting","Highest pending statement count sampled during the minute.",steps=[(None,green),(60,amber)],w=6)
stat("Lost operations",12,69,"leonida_xel_lost","Peak Db.lost within the minute. Resets on XEL startup.",steps=[(None,green),(1,pink)],w=6)
stat("Patch revision",18,69,"leonida_xel_rev","Storage diagnostics start with revision 21201.",unit="none",w=6)
chart("XEL   /   pending writes and lost operations",0,72,24,[("Pending","leonida_xel_waiting",aqua),("Lost since startup","leonida_xel_lost",pink)],"Sampled every 30 seconds after the XEL patch is enabled. No samples before deployment.")
row("06    /    Character appearance and spawn",80)
chart("Character appearance   /   reports per minute",0,81,12,[("Change reported","leonida_skin_changed",aqua),("Build failed","leonida_skin_failed",pink),("Not on foot","leonida_skin_on_foot_error",amber)],"Not on foot is a subset of build failures. A later change may mean the game retried. Reports do not prove that other clients saw the correct outfit.",bars=True)
chart("Spawning   /   reports per minute",12,81,12,[("Placed","leonida_spawn_done",aqua),("Landing blocked","leonida_spawn_blocked",pink),("Assembled","leonida_spawn_assembled",blue),("Not assembled","leonida_spawn_fallback",amber)],"One spawn can generate multiple stages. A character using a preset may skip assembly. Treat these reports as diagnostic signals only.",bars=True)
for p in panels:
    y = p["gridPos"]["y"]
    p["gridPos"]["y"] -= sum(y>r for r in (1,6,44))
    if p["type"]=="stat":
        if p["title"] in ("Longest frame","Data wait time"):
            p["targets"][0]["expr"]+=" / 1000"
            p["fieldConfig"]["defaults"].update(unit="suffix: s",decimals=2,
                thresholds=dict(mode="absolute",steps=[dict(value=n,color=c) for n,c in [(None,aqua),(0.2,amber),(1,pink)]]))
        p["title"]=short_labels.get(p["title"],p["title"])
dashboard=dict(title="Leonida RP · Diagnostics",uid="leonida-live",tags=["Leonida","FasterMP","XEL"],
    description="Server health and synchronization as reported by clients.",editable=False,
    schemaVersion=39,version=2,timezone="browser",refresh="30s",time={"from":"now-1h","to":"now"},
    timepicker={"refresh_intervals":["15s","30s","1m","5m"]},graphTooltip=1,panels=panels,
    links=[dict(title="Alerts",type="link",url="http://127.0.0.1:9090/alerts",targetBlank=True,icon="bell"),
           dict(title="Prometheus",type="link",url="http://127.0.0.1:9090/query",targetBlank=True,icon="external link")])
path=Path(__file__).parent/"dashboards"/"leonida.json"
path.parent.mkdir(exist_ok=True)

descriptions = {
    "Build": "FasterMP build number from the service startup log.",
    "Server uptime": "Elapsed time since the game service entered the active state. A restart resets this timer.",
    "VPS CPU": "CPU time spent working across all virtual CPUs between collector samples. Idle and I/O wait time are excluded.",
    "VPS RAM": "Share of total memory in use, calculated from Linux MemAvailable. Reclaimable cache can count as available.",
    "Free disk": "Space available on the filesystem that stores /var/lib/leonida-rp.",
    "Memory usage": "Total VPS usage includes the game service. The service line shows systemd MemoryCurrent. Do not add the two lines.",
    "Disk   /   free space": "Available space on the game data filesystem. A steady decline can indicate growing logs or database files.",
}
for panel in panels:
    if panel["title"] in descriptions:
        panel["description"] = descriptions[panel["title"]]

pages = {"live": "Diagnostics", "sync": "Synchronization", "sync220": "Diagnostics 220", "clients": "Client activity",
         "capacity": "VPS capacity", "monitor": "Monitoring health"}


def publish(key, description):
    links = [dict(title=name, type="link", url="/d/leonida-"+slug+"/"+name.lower().replace(" ", "-"),
                  keepTime=True, targetBlank=False, icon="dashboard")
             for slug, name in pages.items() if slug != key
             and (slug not in ("sync","sync220") or key in ("live","sync","sync220"))]
    model = dict(dashboard, panels=panels, title="Leonida RP · "+pages[key], uid="leonida-"+key,
                 description=description, links=links+dashboard["links"])
    file = path if key == "live" else path.with_name("leonida-"+key+".json")
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(file)


def guide(title, body):
    add("text", title, 0, 0, 24, 4, options=dict(mode="markdown", content=body))


def player_history(y):
    chart("Players online",0,y,24,[("Connected players","leonida_players_online",aqua)],
          "FasterMP roster size sampled every 30 seconds. Hover to see the count at a given time. Gaps indicate missing readings. Short sessions between polls can be missed.")
    panel = panels[-1]
    panel["fieldConfig"]["defaults"]["custom"]["lineInterpolation"] = "stepAfter"
    panel["options"]["legend"]["calcs"] = ["lastNotNull", "max"]
    panel["maxDataPoints"] = 3000


for panel in panels:
    if panel["gridPos"]["y"] >= 4:
        panel["gridPos"]["y"] += 8
player_history(4)
def replica_charts(y):
    chart("NPC vehicles · position differences",0,y,12,[
        ("Replica deviation", "leonida_sync_peak_m",aqua),
        ("Before engine correction", "leonida_sync_recovery_m",pink)],
        "Peak values per minute. Replica deviation measures the horizontal distance to the line segment between two owner samples. "
        "The engine reports the pre-correction distance in vehicle_recover. The two measurements may refer to different vehicles. Gaps indicate missing data.",unit="lengthm",dec=1)
    chart("Nearby spawns · in view",12,y,12,[
        ("Vehicles within 18 m","leonida_sync_frame",blue),("Pedestrian locations within 10 m","leonida_sync_footframe",amber)],
        "In-view samples taken after an entity registers near another player. The check uses the vehicle replica or the pedestrian position reported by the server. "
        "Obstacles can obscure the entity. The sample cannot identify the first rendered frame.")
    chart("Aiming · observer’s view",0,y+8,12,[
        ("Readings","leonida_sync_aim",aqua),("Missing aim point","leonida_sync_missing",pink),("Unreadable","leonida_sync_unknown",muted)],
        "The observer must be within 35 m at a similar elevation. The client checks aim twice, half a second apart. "
        "Readings include responses with and without an aim point. Unreadable samples appear separately.")
    chart("Damage · driver and passenger discrepancies",12,y+8,12,[
        ("Windows","leonida_sync_bits",amber),("Doors","leonida_sync_doors",violet),("Body","leonida_sync_body",pink)],
        "The driver and passenger disagree twice on the same part or report body health values at least 8 percentage points apart. "
        "The same damage may appear in multiple readings. An ownership change resets the pair.")

# Keep all established panel IDs and links unchanged.
end_y = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in panels)
row("07    /    Synchronization · vehicles, pedestrians and players",end_y)
replica_charts(end_y+1)
panels.sort(key=lambda panel: panel["gridPos"]["y"])
publish("live", dashboard["description"])
panels = []
guide("World and player synchronization",
      "**Last complete minute** · These readings come from the server and available clients. "
      "A comparison count of zero means there were no eligible samples. A dash indicates a missing measurement. "
      "The same result can appear twice when the dashboard refreshes every 30 seconds.\n\n"
      "Check the comparison count first. Hover over a chart to compare the same instant across panels.")
stat("Players online",0,4,"leonida_players_online","Latest count of connected players.")
stat("Vehicle comparisons",4,4,"leonida_sync_same","Valid samples with a height difference under 4 m.")
stat("Window comparisons",8,4,"leonida_sync_glass","Pairs with a car.windows reading from both clients.")
stat("Aim readings",12,4,"leonida_sync_aim","Responses that include a valid aim point or explicitly report a missing point.")
stat("Traffic density",16,4,"leonida_sync_density","Last traffic setting in the minute. 100% is the game’s default density.",unit="percent")
stat("Server reports",20,4,'min({__name__=~"leonida_sync_(view|road)_batches"}) and on() leonida_sync_view_batches and on() leonida_sync_road_batches',
     "The lower of the traffic and player report counts, usually four per minute. A missing series produces a dash.",steps=[(None,amber),(4,aqua)])
row("01    /    What players see",7)
replica_charts(8)
row("02    /    Street traffic and pedestrians",24)
chart("NPC vehicle stalls and corrections",0,25,12,[
    ("Shared vehicles","leonida_sync_stall_ambient_shared",aqua),("Replicas with drivers","leonida_sync_stall_npc_copy",blue),
    ("Persistent corrections","leonida_sync_persistent",pink)],
    "Engine reports per minute. Several entries may refer to the same vehicle.")
chart("Replica position and movement",12,25,12,[
    ("Deviation ≥12 m","leonida_sync_far",amber),("Height mismatch","leonida_sync_level",violet),("Stationary in view","leonida_sync_stuck",pink)],
    "A height difference of at least 4 m excludes the sample from movement analysis. "
    "A stalled replica moves at less than 1 m/s while the source is moving and the positions differ by at least 12 m.")
chart("Vehicle spawning · delays",0,33,12,[
    ("Request limit","leonida_sync_gate_budget",violet),("Occupied seat","leonida_sync_gate_site",amber),
    ("Requests","leonida_sync_requested",aqua)],"Sum of vehicle_window counters for the minute. One replica may wait for several cycles.",log=True)
chart("Character spawning · progress",12,33,12,[
    ("Started","leonida_sync_begin",blue),("Matched","leonida_sync_matched",aqua),
    ("Timed out","leonida_sync_discover_timeout",pink)],"Reports from pedspawn. A model match may occur in the next minute.")
chart("Replicas near players",0,41,12,[
    ("Vehicles within 18 m","leonida_sync_near",blue),("Pedestrian locations","leonida_sync_foot",amber),("Ownership changes","leonida_sync_handoffs",violet)],
    "Nearby registrations checked by the client and a separate server-wide count of ownership changes for shared vehicles.")
chart("Automatic load reduction",12,41,12,[
    ("Pedestrian spawn pauses","leonida_sync_holds",aqua),("Traffic reductions","leonida_sync_relief",amber)],
    "Confirmed short pauses in pedestrian spawning and traffic reductions after the server verifies a discrepancy.",bars=True)
row("03    /    Combat and measurement quality",49)
chart("Melee · damage after a hit",0,50,12,[
    ("Events","leonida_sync_impacts",blue),("Readable","leonida_sync_clean",aqua),("No health or armor loss","leonida_sync_no_loss",pink)],
    "Includes player combat events received by the server. Health comparisons exclude overlapping hits, rejected actions and late samples. "
    "The reports cannot show hits the engine failed to register.")
chart("Vehicle replica availability",12,50,12,[
    ("Shared vehicles","leonida_sync_shared",blue),("NPC drivers","leonida_sync_driver",aqua),("No replica reading","leonida_sync_unbound",amber)],
    "The driver API returns up to 16 entries and excludes some vehicles. A missing entry cannot tell you whether the game displayed the model.")
chart("Movement samples · response quality",0,58,12,[
    ("Sent","leonida_sync_asked",aqua),("Late","leonida_sync_timeout",amber),
    ("Rejected","leonida_sync_invalid",pink),("API unavailable","leonida_sync_unavailable",muted)],
    "Responses expire after 600 ms. A zone change, ownership change or inconsistent state can end a comparison.")
chart("Observation coverage",12,58,12,[
    ("Players online","leonida_players_online",blue),("Clients reporting stats","leonida_reporters",aqua),("In-vehicle pairs","leonida_sync_pairs",violet)],
    "Reporting clients provide engine statistics. In-vehicle pairs count driver and passenger comparisons during the last complete minute.")
row("04    /    Engine history · before and after deployment",66)
chart("Street traffic · engine reports",0,67,12,[
    ("Stalls","leonida_traffic_stalls",amber),("Corrections","leonida_vehicle_recoveries",pink),
    ("Traffic gaps","leonida_ambient_gaps",blue)],
    "The monitor also collected these data before the resource update. Corrections include all reported vehicle corrections. Gaps refer to ambient_shared.")
chart("Missing replicas · share of reports",12,67,12,[
    (label, f"100 * leonida_{k}_short / leonida_{k}_checks and (leonida_{k}_checks > 0)", color)
    for label,k,color in [("Pedestrians","foot",aqua),("Moving","moving",amber),("Parked","parked",blue)]],
    "Percentage of reports with incomplete visibility among reports expecting at least one replica. Gaps indicate missing samples.",unit="percent",dec=1,top=100)
row("05    /    Replica movement · engine measurements",75)
chart("Position error · replica and target",0,76,12,[
    ("Replica P95","leonida_sync_trace_p95_peak",pink),
    ("Target P95","leonida_sync_target_p95_peak",aqua),
    ("Replica peak","leonida_sync_trace_peak",amber)],
    "Highest values from veh_trace windows with at least 20 scored NPC movement samples. "
    "Replica and target values are independent per-minute peaks. Position error alone cannot establish whether a jump was visible on screen.",unit="lengthm",dec=2,log=True)
chart("Replica lags behind an accurate target",12,76,12,[
    ("Replica error ≥12 m, target error ≤1 m","leonida_sync_body_behind",pink),
    ("Replica <1 m/s, source ≥5 m/s","leonida_sync_still_trace",amber)],
    "Counts windows with a P95 replica error of at least 12 m. The first series compares errors in the same report. "
    "The second compares average replica speed with the final source speed reading. The categories can overlap.")
chart("Stalls by receiving client",0,84,12,[
    ("Highest client count","leonida_sync_top_stalls",amber),
    ("Total","leonida_sync_stall_ambient_shared + leonida_sync_stall_npc_copy",blue),
    ("Reporting clients","leonida_sync_stall_sources",aqua)],
    "Counts live traffic entries in STATS and excludes crash recorder replays. The client reporting the most stalls can change from minute to minute.")
chart("Nearby vehicles and sampling during load reduction",12,84,12,[
    ("Engine windows","leonida_sync_trace_windows",blue),("Readings under reduced load","leonida_sync_range_during",violet),
    ("Assigned within 18 m","leonida_sync_near",aqua)],
    "Engine windows cover all observed traffic. During density reductions, the monitor also counts outgoing diagnostic requests.")
chart("First confirmation of a driver replica",0,92,12,[
    ("Total","leonida_sync_pop_shown",aqua),("Within 60 m","leonida_sync_pop_close",amber),
    ("After ≥2 s","leonida_sync_pop_waittwo",pink)],
    "Based on traffic_pop events from clients that send them. The distance cutoff is strictly below 60 m. A model and position are available, but the replica may still be off screen. Buckets follow public build 213.")
chart("Disappearing replicas and position errors",12,92,12,[
    ("Tracking ended","leonida_sync_pop_gone",violet),("Near a player","leonida_sync_pop_lostnear",amber),
    ("Over 8 m from target","leonida_sync_pop_offtarget",pink)],
    "Based on traffic_pop reports. The first two series count tracking sessions that ended. The third counts state readings. Missing reports leave the series empty.")
row("06    /    State delivery and interactions",100)
def missing_ratio(band):
    a=f"leonida_sync_range_{band}gap"
    b=f"leonida_sync_range_{band}got"
    return f"100 * {a} / ({a}+{b}) and (({a}+{b})>0)"
chart("Sequence gaps by distance",0,101,12,[
    ("Within 60 m",missing_ratio("near"),aqua),("60–150 m",missing_ratio("mid"),amber),("Over 150 m",missing_ratio("far"),violet)],
    "Missing sequence numbers divided by the total number received and skipped. The engine may deliberately send fewer updates. "
    "Distance is measured when the report arrives, so it may differ from the distance at each update.",unit="percent",dec=1,top=100)
chart("Gaps of 250 ms or more",12,101,12,[
    ("Observer frame","leonida_sync_frame250",pink),("Waiting for state","leonida_sync_wait250",blue)],
    "Client reports with a maximum gap of at least 250 ms. Multiple reports may describe the same pause.")
chart("Combat and XEL interactions",0,109,12,[
    ("Unknown weapon · player","leonida_sync_unknown_player",pink),("Unknown weapon · other","leonida_sync_unknown_object",amber),
    ("Search retry failed","leonida_sync_street_retry",violet),("Vehicle entry blocked","leonida_seat_stuck",blue)],
    "Rejections are aggregated. An unmatched search target and an interrupted interaction can produce the same entry. A rejection cannot identify a specific hit.")
chart("Client measurement availability",12,109,12,[
    ("Registered","leonida_sync_api_clients",blue),("Shared vehicles","leonida_sync_api_bridge",pink),
    ("Drivers","leonida_sync_api_nearby",amber),("Field of view","leonida_sync_api_camera",aqua)],
    "Last reading in the minute. The client checks whether the required functions exist. A particular vehicle may still lack a matching replica.")
row("07    /    Correction outcomes and punch damage",117)
chart("First impulse · outcome and reasons for skipping",0,118,12,[
    ("Sent","leonida_sync_gate_kick_sent",aqua),("forward","leonida_sync_gate_kick_forward",blue),
    ("path_car","leonida_sync_gate_kick_path_car",violet),("collision","leonida_sync_gate_kick_collision",pink),
    ("ahead","leonida_sync_gate_kick_ahead",amber)],
    "Most frequent kick_gate codes in traffic_stall. Safety checks can block an impulse. The total may fall below the stall count because rare codes are omitted.")
chart("Vehicle movement after a burst of impulses",12,118,12,[
    ("Completed bursts","leonida_sync_burst_ends",blue),("Error decreased","leonida_sync_burst_better",aqua),
    ("Moved <0.5 m and error increased","leonida_sync_burst_worse_still",pink)],
    "Compares gap_before_m and gap_after_m within one traffic_burst_end event. Starts and ends can fall in different minutes. Reporting limits can omit either event.")
chart("Replica speed at the end of a correction",0,126,12,[
    ("Source ≥5 m/s","leonida_sync_carry_ends",blue),
    ("Of which replica <1 m/s","leonida_sync_carry_still",amber)],
    "Final speed reading in vehicle_carry_end. It captures a single instant and cannot predict subsequent movement.")
chart("Punches · largest HP drop",12,126,12,[
    ("HP loss","leonida_sync_bare_peak",pink)],
    "Largest difference between pre-hit HP and the minimum shortly after the hit. Includes only weapon=bare samples without overlapping events or a nearby rejection. An empty series means no qualifying sample.")
row("08    /    NPC vehicle stalls · replica rechecks",134)
when=" Counted in the minute the report arrives. Repeated status readings are ignored. Restarts and missing data can leave gaps."
chart("Is the replica still lagging behind?",0,135,12,[
    ("Rechecks","leonida_sync_replica_retry",blue),
    ("Error persisted","leonida_sync_replica_repeatgap",pink),
    ("Conditions cleared","leonida_sync_replica_clear",aqua)],
    "The first reading requires a moving source, an error of at least 12 m and a replica moving below 1 m/s within 80 m. The next check follows after 1.1–1.95 s. A change in conditions may still leave some error. Results can arrive in the next minute."+when)
chart("NPC drivers · confirmation from both clients",12,135,12,[
    ("Requests to both clients","leonida_sync_replica_checks",blue),
    ("Confirmed","leonida_sync_replica_confirmed",aqua)],
    "Applies only to temporary street drivers after another stall with an error of at least 24 m. Both clients must confirm within 280 ms that both positions are off screen. Without confirmation, the operation stops."+when)
chart("Removing a driver from traffic",0,143,12,[
    ("Engine confirmed","leonida_sync_replica_retired",aqua),
    ("Rejected or failed","leonida_sync_replica_refused",pink)],
    "Result of a request to retire a temporary NPC driver. The result says nothing about whether the vehicle respawned or appeared on screen. At most one attempt every 45 s."+when)
chart("Stalls and corrections in the same minute",12,143,12,[
    ("Traffic stalls","leonida_sync_stall_ambient_shared + leonida_sync_stall_npc_copy",amber),
    ("Engine corrections","leonida_vehicle_recoveries",blue),
    ("Error persisted","leonida_sync_replica_repeatgap",pink)],
    "Independent counters across the server. One vehicle may stall several times. Events in the same minute may involve different objects."+when)
row("09    /    Aiming and punches · client readings",151)
chart("Aiming · second reading after 170 ms",0,152,12,[
    ("Point appeared","leonida_sync_action_aimlate",aqua),
    ("Point still missing","leonida_sync_action_aimstillmissing",pink),
    ("Point disappeared","leonida_sync_action_aimended",amber)],
    "Two readings from the same observer. A disappearing point can mean the player stopped aiming. If both readings lack a point, compare the count with aim checks in section 01."+when)
chart("Sudden changes in aim direction",12,152,12,[
    ("Change ≥100°","leonida_sync_action_aimturn",pink),
    ("Initial readings","leonida_sync_aim",blue)],
    "Smallest angle between aim directions sampled about 170 ms apart. Model rotation requires a separate check. Initial readings come from 15-second reports. Direction changes may arrive later."+when)
chart("Punches · attack input and game response",0,160,12,[
    ("Attack inputs","leonida_sync_action_attempt",blue),
    ("Combat active","leonida_sync_action_native",aqua),
    ("Reading unavailable","leonida_sync_action_unknown",amber)],
    "Counts distinct unarmed attack inputs while on foot in zone 0. The game reports combat state at the time of input and about 110 ms later. The count can differ from the number of punches thrown."+when)
chart("Punches · matching inputs to hit events",12,160,12,[
    ("Event within window","leonida_sync_action_paired",aqua),
    ("No match","leonida_sync_action_noimpact",amber),
    ("PvP damage ≥100 reported","leonida_sync_action_large",pink)],
    "Each attack input can match one event by time, including an event against an object. Misses and delays can leave inputs unmatched. Compare large PvP damage reports with HP loss in section 07. These counts cannot establish hit accuracy."+when)
for panel in panels:
    if panel["type"]=="timeseries":
        panel["fieldConfig"]["defaults"]["custom"]["lineInterpolation"]="stepAfter"
        panel["fieldConfig"]["defaults"]["custom"]["showPoints"]="auto"
        panel["maxDataPoints"]=1800
publish("sync","Leonida RP · movement synchronization, NPC visibility, aiming, combat and vehicle damage.")
panels = []
guide("Reading client activity",
      "**Online counts are sampled every 30 seconds.** Event charts cover one complete minute per reading. Several scrapes can repeat the same minute. "
      "A zero means no matching reports arrived. A dash means the measurement is unavailable. "
      "Use the info icon on each panel for definitions.")
stat("Server slots",0,4,"leonida_slots","Configured player limit.",w=4)
stat("Players online",4,4,"leonida_players_online","Current FasterMP connections, including clients that send no STATS reports.",w=4)
player_history(7)
stat("Reporting clients",8,4,"leonida_reporters","Distinct STATS senders in the last complete minute. Silent clients are excluded.",w=4)
stat("Join reports",12,4,"leonida_joins","Client join events in the last complete minute. Reconnects can generate additional reports.",w=6)
stat("Crash reports",18,4,"leonida_title_crash","Client title_crash events in the last complete minute. A crash can prevent a client from reporting.",steps=risk,w=6)
chart("Client events per minute",0,15,12,[("Joins","leonida_joins",blue),("Crash reports","leonida_title_crash",pink)],
      "Compare join and crash reports around an incident. These are event counts, so the same player may appear more than once.")
chart("Telemetry volume per minute",12,15,12,[("All STATS","leonida_stats_samples",aqua),("Peer snapshots","leonida_snapshots",violet)],
      "STATS includes events and periodic peer snapshots. Snapshots contain frame measurements and may include RTT. Missing snapshots can explain gaps in latency charts.")
chart("Reports per reporting client",0,23,12,[("Average","leonida_stats_samples / (leonida_reporters > 0)",blue)],
      "STATS messages divided by distinct senders in the same minute. Minutes without senders are omitted.",dec=2)
chart("Snapshots with a long frame",12,23,12,[("At least 1 second","100 * leonida_long_frames / (leonida_snapshots > 0)",amber)],
      "Share of peer snapshots reporting a maximum frame time of at least one second. Pausing can also cause long frames. Minutes without snapshots are omitted.","percent",dec=1,top=100)
publish("clients","Join and crash reports, telemetry volume and client frame stalls.")

panels = []
guide("Reading VPS capacity",
      "**Start with available RAM and free disk space.** Compare load with CPU usage before diagnosing a bottleneck. "
      "The game service is included in VPS totals. Hardware history starts when the collector starts.")
ram = "leonida_ram_bytes - leonida_ram_used_bytes"
disk = "100 * leonida_free_bytes / leonida_disk_bytes"
load = "leonida_load1 / leonida_cpu_count"
stat("Virtual CPUs",0,4,"leonida_cpu_count","Logical processors visible to the VPS.",w=6)
stat("Total RAM",6,4,"leonida_ram_bytes","Total physical memory visible to Linux.","bytes",1,w=6)
stat("Disk capacity",12,4,"leonida_disk_bytes","Total size of the filesystem holding the game data.","bytes",1,w=6)
stat("Disk free",18,4,disk,"Available space as a percentage of capacity. The disk alert fires after two minutes below 15%.","percent",1,[(None,pink),(15,green)],w=6)
chart("One-minute load per vCPU",0,7,12,[("Load per vCPU",load,amber)],
      "Linux one-minute load average divided by logical CPU count. A value of 1 means one runnable or uninterruptible task per CPU on average. I/O waits can raise load.",dec=2)
chart("Available memory",12,7,12,[("Available RAM",ram,aqua)],
      "Linux estimate of how much memory applications can use without swapping. Includes reclaimable memory.","bytes",dec=2)
chart("Game service share of total RAM",0,15,12,[("Game service","100 * leonida_app_ram_bytes / leonida_ram_bytes",violet)],
      "Memory charged to the game service by systemd divided by total VPS RAM.","percent",dec=2,top=100)
chart("Automatic service restarts",12,15,12,[("systemd restarts","leonida_restarts",blue)],
      "Current systemd NRestarts counter. A rise indicates automatic recovery. Manual starts may reset the counter. Do not sum samples.")
publish("capacity","CPU demand, memory headroom, storage capacity and automatic restarts.")

panels = []
guide("Tracing missing data",
      "**Check the scrape first, then the VPS collector.** If both are healthy, compare sample age with log delay. "
      "Logs cover completed minutes, so they normally trail the latest VPS sample. A gap means no value was available.")
up = 'up{job="leonida"}'
duration = 'scrape_duration_seconds{job="leonida"}'
samples = 'scrape_samples_scraped{job="leonida"}'
age = "time() - leonida_collector_last_success"
delay = "time() - leonida_window_end_seconds"
status = {0:("Failed",pink),1:("OK",green)}
stat("Prometheus scrape",0,4,up,"Whether Prometheus could read the local exporter on its last attempt.",maps=status,w=6)
stat("VPS collection",6,4,"leonida_collector_ok","OK requires a successful latest poll less than 75 seconds old.",maps=status,w=6)
stat("Collector errors",12,4,"leonida_collector_errors","Failed polls since this collector process started. Restarting it resets the counter.",w=6)
stat("Samples scraped",18,4,samples,"Number of metric samples read on the latest scrape. Optional client fields can change this count.",w=6)
chart("Data freshness",0,7,12,[("Last successful poll",age,aqua),("Last complete log minute",delay,amber)],
      "Seconds since the collector succeeded and since the end of the latest log window. A rising line across several polls warrants investigation.","s")
chart("Exporter response time",12,7,12,[("Scrape duration",duration,blue)],
      "Time Prometheus spent scraping the local exporter. The VPS is polled separately.","s",dec=4)
chart("Successful scrapes over five minutes",0,15,12,[("Success rate",'100 * avg_over_time('+up+'[5m])',aqua)],
      "Percentage of recorded scrape attempts that succeeded in the preceding five minutes. Periods when Prometheus itself was offline have no samples.","percent",dec=1,top=100)
chart("Metric samples per scrape",12,15,12,[("Samples",samples,violet)],
      "A large drop can mean that the collector stopped publishing VPS data. Smaller changes are expected when optional telemetry appears or disappears.")
publish("monitor","Prometheus scrape success, collector errors, response times and log freshness.")

panels = []
guide("Update delivery and vehicle state",
      "**Section 00** shows current VPS data. Check player activity and sample counts first. "
      "**Sections 01–03** require FasterMP reports exported using schema version 1. "
      "They cover the last complete minute of incoming reports. The 300 ms threshold applies to the age of an observation. "
      "Missing exports leave gaps in these charts.")
def met(key):
    return "leonida_sync220_"+key

def group220(title,x,y,entries,desc,unit="short",dec=0):
    chart(title,x,y,12,[(name,met(key),color) for name,key,color in entries],desc,unit,dec=dec)

stat("Export status",0,4,met("status"),"Status of the current file on the collector host.",w=6,
     maps={0:("No export",muted),1:("Data available",aqua),2:("Stale",amber),
           3:("Invalid format",pink),4:("Empty minute",muted)})
stat("Reports",6,4,met("reports"),"Includes final reports. A single player can generate multiple reports.")
stat("Final reports",10,4,met("final"),"The remaining portion of the interval when a session ends.")
stat("With host timing",14,4,met("host_reports"),"At least one of the three host stages has a sample.",w=6)
stat("VPS build",20,4,"leonida_build","Independent reading from Leonida. The build number alone cannot confirm support for timing measurements.")
row("01    /    Movement and game pauses",7)
motion=[("On foot","foot",aqua),("In a vehicle","vehicle",blue),("Idle","idle",muted)]
chart("Observations older than 300 ms",0,8,12,[
    (name,"100 * "+met(k+"_stale")+" / ("+met(k+"_samples")+" > 0)",c)
    for name,k,c in motion],"Percentage within each group. Missing samples leave gaps. "
    "Movement requires a speed above 0.5 m/s. Excludes inactive frames and unknown player states.",
    "percent",dec=2,top=100)
group220("State observations",12,8,[(n,k+"_samples",c) for n,k,c in motion]+[
    ("Game inactive","inactive",amber),("Unclassified","unclassified",violet)],
    "Avoid adding repeated readings for the same minute. Unclassified observations include dead players.")
group220("Gaps longer than one second",0,16,[("Game active","gap_running",pink),
    ("Loading","gap_loading",blue),("Clock stopped","gap_stopped",amber),
    ("Unknown state","gap_unknown",muted)],"Categories depend on the game clock and loading state.")
group220("Longest gap during active play",12,16,[("Maximum","gap_max_ms",pink)],
    "Longest measured gap over one second while the game clock was running, capped at 60 s.","ms")
group220("Frames by game state",0,24,[("Active","frames_running",aqua),("Loading","frames_loading",amber),
    ("Paused or unknown","frames_other",muted)],"Total frames observed across reports, without conversion to FPS.")
group220("Measurement coverage",12,24,[("Reports","reports",blue),("With host timing","host_reports",aqua),
    ("Unknown host build","unknown_host",amber),("Final reports","final",violet)],"Sources may overlap. "
    "The required server build alone cannot identify the version actually running.")
row("02    /    Update delivery stages",32)
stages=[("Send interval","sender",violet),("Receive interval","ingress",blue),("Host queue","host_queue",amber),
        ("Client commands","command",aqua),("Client datagrams","client_queue",pink),
        ("Receipt → in-game reading","render",green),("RTT","rtt",blue)]
for i,(title,part) in enumerate([("State update intervals",stages[:2]),("Queues",stages[2:5]),("Receipt and RTT",stages[5:])]):
    for x,suffix,label in ((0,"mean_ms","weighted mean"),(12,"max_ms","maximum")):
        group220(title+" · "+label,x,33+i*8,[(n,k+"_"+suffix,c) for n,k,c in part],
            "Each stage has its own sample count. Times are capped at 60 s. Queue measurements include discarded datagrams. "
            "The in-game reading marks the first observation in the statistics. Differences between clocks cannot establish one-way latency.",
            "ms",2)
for x,title,part in ((0,"Host samples",stages[:3]),(12,"Client samples",stages[3:])):
    group220(title,x,57,[(n,k+"_samples",c) for n,k,c in part],
             "The host requires negotiated WS_SYNC_TIMING support. Missing samples leave latency unknown.")
row("03    /    Vehicles, seats and control handoffs",65)
for i,(title,part) in enumerate([
    ("Identification and loading",[("Vehicle missing","missing"),("Ambiguous","ambiguous"),
        ("Model mismatch","model_mismatch"),("Model","model_pending"),("Collision","collision_pending"),("Streaming","stream_pending")]),
    ("Seat readings",[("Unknown","seat_unread"),("Occupied by someone else","occupied"),
        ("Empty","empty"),("Confirmed","confirmed")]),
    ("Waiting for seat occupancy",[("Driver","driver_wait"),("Passenger","passenger_wait"),
        ("Entry animation","entry_animation")]),
    ("Ownership and state version",[("Owner changed","owner_change"),("New epoch","epoch_change"),
        ("Rejected epoch","epoch_mismatch")])]):
    group220(title,(i%2)*12,66+(i//2)*8,[(n,"car_"+k,c) for (n,k),c in zip(part,[blue,amber,pink,aqua,violet,green])],
        "Consecutive observations may refer to the same vehicle. An unreliable seat reading cannot establish that the seat is empty.")
# Keep the existing interval panel IDs stable for links and annotations.
for p in panels:
    if p["gridPos"]["y"] >= 7:
        p["gridPos"]["y"] += 17
row("00    /    VPS data · available without a 220 export",7)
chart("Players and gaps in updates",0,8,12,[
    ("Players online","leonida_players_online",aqua),
    ("Frame ≥250 ms","leonida_sync_frame250",pink),
    ("Wait ≥250 ms","leonida_sync_wait250",blue)],
    "The player count comes from the current reading. Other series count reports with a gap during the last complete minute. "
    "A pause can appear in several reports. An empty server normally produces no reports.")
chart("NPC vehicles · replica and target deviation",12,8,12,[
    ("Replica P95","leonida_sync_trace_p95_peak",pink),
    ("Target P95","leonida_sync_target_p95_peak",aqua)],
    "Independent P95 peaks from veh_trace reports with at least 20 scored samples. "
    "A deferred correction can also cause prolonged replica deviation.",unit="lengthm",dec=2)
chart("Aiming · point and direction changes",0,16,12,[
    ("Readings","leonida_sync_aim",blue),
    ("Missing aim point","leonida_sync_missing",amber),
    ("Change ≥100°","leonida_sync_action_aimturn",pink)],
    "Aim directions are compared about 170 ms apart. A change may arrive in the next minute. "
    "Check model rotation separately.")
chart("Melee · inputs and contacts",12,16,12,[
    ("Attack inputs","leonida_sync_action_attempt",blue),
    ("Matched event","leonida_sync_action_paired",aqua),
    ("No match","leonida_sync_action_noimpact",amber)],
    "An input can match an event involving an object. Misses and delays can leave inputs unmatched. "
    "These counts cannot establish hit accuracy.")
panels.sort(key=lambda p:(p["gridPos"]["y"],p["gridPos"]["x"]))
publish("sync220","VPS baseline and FasterMP interval reports covering movement, the game clock, latency and vehicle seats.")
