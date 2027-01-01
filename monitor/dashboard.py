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

pages = {"live": "Diagnostics", "sync": "Synchronizacja", "sync220": "Diagnostyka 220", "clients": "Client activity",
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
    chart("Auta NPC · różnice pozycji",0,y,12,[
        ("Odczyt kopii", "leonida_sync_peak_m",aqua),
        ("Przed korektą silnika", "leonida_sync_recovery_m",pink)],
        "Maksimum w minucie. Odczyt kopii mierzy odległość poziomą od odcinka między dwiema próbkami właściciela. "
        "Korekta silnika pochodzi z vehicle_recover. Oba pomiary mogą dotyczyć różnych aut. Brak danych zostawia przerwę.",unit="lengthm",dec=1)
    chart("Bliskie rejestracje · w kadrze",12,y,12,[
        ("Auta do 18 m","leonida_sync_frame",blue),("Miejsca pieszych do 10 m","leonida_sync_footframe",amber)],
        "Liczba odczytów w kadrze po rejestracji blisko innego gracza. Przy aucie sprawdzamy kopię, przy pieszym punkt z serwera. "
        "Przeszkoda może zasłaniać obiekt. Wynik nie określa pierwszej wyrenderowanej klatki.")
    chart("Celowanie · punkt u obserwatora",0,y+8,12,[
        ("Odczyty","leonida_sync_aim",aqua),("Brak punktu","leonida_sync_missing",pink),("Nieczytelne","leonida_sync_unknown",muted)],
        "Próbki po dwóch odczytach celowania w odstępie pół sekundy, dla obserwatora do 35 m na zbliżonej wysokości. "
        "Odczyty obejmują odpowiedzi z punktem i bez niego. Nieczytelne pokazano osobno.")
    chart("Uszkodzenia · różnice między siedzeniami",12,y+8,12,[
        ("Szyby","leonida_sync_bits",amber),("Drzwi","leonida_sync_doors",violet),("Karoseria","leonida_sync_body",pink)],
        "Próbki kierowcy i pasażera różne dwukrotnie na tym samym elemencie lub o ≥8 punktów procentowych stanu nadwozia. "
        "Jedno uszkodzenie może wystąpić w kilku odczytach. Zmiana właściciela resetuje parę.")

# Keep all established panel IDs and links unchanged.
end_y = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in panels)
row("07    /    Synchronizacja · auta, piesi i gracze",end_y)
replica_charts(end_y+1)
panels.sort(key=lambda panel: panel["gridPos"]["y"])
publish("live", dashboard["description"])
panels = []
guide("Synchronizacja świata i graczy",
      "**Ostatnia pełna minuta** · Dane poniżej pochodzą z serwera oraz z dostępnych klientów. "
      "Zero przy liczbie porównań oznacza brak próbki do oceny. Kreska oznacza brak pomiaru. "
      "Ten sam wynik może powtórzyć się przy odświeżaniu co 30 sekund.\n\n"
      "Najpierw sprawdź liczbę porównań. Najedź na wykres, aby porównać ten sam moment w pozostałych panelach.")
stat("Gracze online",0,4,"leonida_players_online","Ostatni odczyt liczby połączeń.")
stat("Porównania aut",4,4,"leonida_sync_same","Poprawne próbki z różnicą wysokości poniżej 4 m.")
stat("Porównania szyb",8,4,"leonida_sync_glass","Pary z odczytem car.windows po obu stronach.")
stat("Odczyty celowania",12,4,"leonida_sync_aim","Odpowiedzi z poprawnym punktem lub zgłoszonym brakiem punktu.")
stat("Gęstość ruchu",16,4,"leonida_sync_density","Ostatnia wartość parametru ruchu w minucie. 100% oznacza domyślną gęstość gry.",unit="percent")
stat("Raporty serwera",20,4,'min({__name__=~"leonida_sync_(view|road)_batches"}) and on() leonida_sync_view_batches and on() leonida_sync_road_batches',
     "Mniejsza z liczby raportów ruchu i raportów graczy. Zwykle 4 na minutę. Brak jednej serii daje kreskę.",steps=[(None,amber),(4,aqua)])
row("01    /    Co widzą gracze",7)
replica_charts(8)
row("02    /    Ruch uliczny i piesi",24)
chart("Zacięcia i korekty aut NPC",0,25,12,[
    ("Współdzielone auta","leonida_sync_stall_ambient_shared",aqua),("Kopie z kierowcą","leonida_sync_stall_npc_copy",blue),
    ("Korekty persistent","leonida_sync_persistent",pink)],
    "Raporty silnika na minutę. Kilka wpisów może dotyczyć tego samego pojazdu.")
chart("Pozycja i ruch kopii",12,25,12,[
    ("Odchylenie ≥12 m","leonida_sync_far",amber),("Inna wysokość","leonida_sync_level",violet),("Stoi w kadrze","leonida_sync_stuck",pink)],
    "Inna wysokość oznacza różnicę co najmniej 4 m i wyłącza pomiar z oceny ruchu. "
    "Zatrzymana kopia ma prędkość poniżej 1 m/s, potwierdzony ruch u źródła i co najmniej 12 m rozbieżności.")
chart("Tworzenie aut · odroczenia",0,33,12,[
    ("Limit żądań","leonida_sync_gate_budget",violet),("Zajęte miejsce","leonida_sync_gate_site",amber),
    ("Żądania","leonida_sync_requested",aqua)],"Suma liczników vehicle_window w minucie. Jedna kopia może czekać przez wiele cykli.",log=True)
chart("Tworzenie postaci · przebieg",12,33,12,[
    ("Rozpoczęte","leonida_sync_begin",blue),("Dopasowane","leonida_sync_matched",aqua),
    ("Limit czasu","leonida_sync_discover_timeout",pink)],"Raporty pedspawn. Model może zostać dopasowany w następnej minucie.")
chart("Kopie w pobliżu graczy",0,41,12,[
    ("Auta do 18 m","leonida_sync_near",blue),("Miejsca pieszych","leonida_sync_foot",amber),("Zmiany właściciela","leonida_sync_handoffs",violet)],
    "Sprawdzone bliskie rejestracje oraz osobno zmiany właściciela wspólnych aut na całym serwerze.")
chart("Automatyczne odciążenie",12,41,12,[
    ("Pauzy pieszych","leonida_sync_holds",aqua),("Ograniczenia ruchu","leonida_sync_relief",amber)],
    "Potwierdzenia krótkiej pauzy tworzenia pieszych i obniżenia ruchu po potwierdzeniu rozbieżności przez serwer.",bars=True)
row("03    /    Walka i jakość pomiarów",49)
chart("Walka wręcz · obrażenia po trafieniu",0,50,12,[
    ("Zdarzenia","leonida_sync_impacts",blue),("Czytelne","leonida_sync_clean",aqua),("Bez spadku HP i pancerza","leonida_sync_no_loss",pink)],
    "Obejmuje zdarzenia walki graczy odebrane przez serwer. Pomiar zmian zdrowia pomija nakładające się trafienia, odmowy i spóźnione próbki. "
    "Brak rejestracji ciosu w silniku pozostaje niewidoczny.")
chart("Dostępność kopii aut",12,50,12,[
    ("Auta współdzielone","leonida_sync_shared",blue),("Kierowcy NPC","leonida_sync_driver",aqua),("Brak odczytu kopii","leonida_sync_unbound",amber)],
    "API kierowców ma limit 16 wpisów i wyklucza część aut. Brak wpisu nie przesądza, czy model został wyświetlony.")
chart("Próbki ruchu · jakość odpowiedzi",0,58,12,[
    ("Wysłane","leonida_sync_asked",aqua),("Po czasie","leonida_sync_timeout",amber),
    ("Odrzucone","leonida_sync_invalid",pink),("Brak API","leonida_sync_unavailable",muted)],
    "Odpowiedź wygasa po 600 ms. Zmiana strefy, własności lub niespójny stan mogą zakończyć porównanie.")
chart("Zakres obserwacji",12,58,12,[
    ("Gracze online","leonida_players_online",blue),("Źródła statystyk","leonida_reporters",aqua),("Pary w autach","leonida_sync_pairs",violet)],
    "Źródła statystyk dotyczą raportów silnika. Pary w autach oznaczają porównania kierowcy i pasażera w ostatniej pełnej minucie.")
row("04    /    Historia silnika · przed wdrożeniem i po nim",66)
chart("Ruch uliczny · raporty silnika",0,67,12,[
    ("Zacięcia","leonida_traffic_stalls",amber),("Korekty","leonida_vehicle_recoveries",pink),
    ("Przerwy ruchu","leonida_ambient_gaps",blue)],
    "Dane trafiały do monitora także przed zmianą zasobu. Obejmują wszystkie raportowane korekty pojazdów. Przerwy dotyczą ambient_shared.")
chart("Brakujące kopie · udział raportów",12,67,12,[
    (label, f"100 * leonida_{k}_short / leonida_{k}_checks and (leonida_{k}_checks > 0)", color)
    for label,k,color in [("Piesi","foot",aqua),("W ruchu","moving",amber),("Zaparkowane","parked",blue)]],
    "Odsetek raportów o niepełnej widoczności wśród raportów oczekujących co najmniej jednej kopii. Brak próbki pozostawia przerwę.",unit="percent",dec=1,top=100)
row("05    /    Ruch kopii · pomiary silnika",75)
chart("Błąd pozycji · kopia i cel",0,76,12,[
    ("Kopia P95","leonida_sync_trace_p95_peak",pink),
    ("Cel P95","leonida_sync_target_p95_peak",aqua),
    ("Szczyt kopii","leonida_sync_trace_peak",amber)],
    "Najwyższe wartości z okien veh_trace z przynajmniej 20 ocenionymi próbkami ruchu NPC. "
    "Kopia i cel to niezależne maksima w minucie. Błąd nie oznacza skoku widocznego na ekranie.",unit="lengthm",dec=2,log=True)
chart("Kopia odstaje mimo trafnego celu",12,76,12,[
    ("Błąd kopii ≥12 m, celu ≤1 m","leonida_sync_body_behind",pink),
    ("Kopia <1 m/s, źródło ≥5 m/s","leonida_sync_still_trace",amber)],
    "Liczby okien z błędem kopii P95 od 12 m. Pierwsza seria porównuje błędy z tego samego raportu. "
    "Druga zestawia średnią prędkość kopii z końcowym odczytem źródła. Kategorie mogą się pokrywać.")
chart("Zacięcia · koncentracja u odbiorcy",0,84,12,[
    ("Najwięcej u jednego","leonida_sync_top_stalls",amber),
    ("Łącznie","leonida_sync_stall_ambient_shared + leonida_sync_stall_npc_copy",blue),
    ("Zgłaszający","leonida_sync_stall_sources",aqua)],
    "Zlicza wyłącznie bieżące wpisy ruchu ulicznego w STATS. Pomija powtórki z rejestratora awaryjnego. Odbiorca może zmieniać się między minutami.")
chart("Bliskie auta i pomiar podczas odciążenia",12,84,12,[
    ("Okna silnika","leonida_sync_trace_windows",blue),("Odczyty przy odciążeniu","leonida_sync_range_during",violet),
    ("Przydzielone do 18 m","leonida_sync_near",aqua)],
    "Okna silnika dotyczą całego obserwowanego ruchu. Podczas ograniczenia gęstości dodatkowo zliczamy wysłane zapytania diagnostyczne.")
chart("Pierwsze potwierdzenie kopii kierowcy",0,92,12,[
    ("Razem","leonida_sync_pop_shown",aqua),("Do 60 m","leonida_sync_pop_close",amber),
    ("Po ≥2 s","leonida_sync_pop_waittwo",pink)],
    "Zdarzenia traffic_pop, jeśli klient je nadaje. Próg odległości to mniej niż 60 m. Zarejestrowano model z pozycją. To nie dowód pojawienia się w kadrze. Interpretacja przedziałów według publicznej wersji 213.")
chart("Zniknięcia i odchylenia kopii",12,92,12,[
    ("Koniec śledzenia","leonida_sync_pop_gone",violet),("Blisko gracza","leonida_sync_pop_lostnear",amber),
    ("Ponad 8 m od celu","leonida_sync_pop_offtarget",pink)],
    "Raporty traffic_pop. Pierwsze dwie serie zliczają zakończenia śledzenia. Trzecia sumuje odczyty stanu. Brak raportu pozostawia pustą serię.")
row("06    /    Przesyłanie stanu i interakcje",100)
def missing_ratio(band):
    a=f"leonida_sync_range_{band}gap"
    b=f"leonida_sync_range_{band}got"
    return f"100 * {a} / ({a}+{b}) and (({a}+{b})>0)"
chart("Luki numeracji według odległości",0,101,12,[
    ("Do 60 m",missing_ratio("near"),aqua),("60–150 m",missing_ratio("mid"),amber),("Ponad 150 m",missing_ratio("far"),violet)],
    "Przerwy w sekwencji podzielone przez sumę odebranych i pominiętych numerów. Silnik może celowo rzadziej przesyłać stan. "
    "Odległość jest odczytywana w chwili nadejścia raportu, a nie dla każdej aktualizacji.",unit="percent",dec=1,top=100)
chart("Przerwy powyżej 250 ms",12,101,12,[
    ("Klatka obserwatora","leonida_sync_frame250",pink),("Oczekiwanie na stan","leonida_sync_wait250",blue)],
    "Liczba raportów klienta z maksymalnym odstępem co najmniej 250 ms. Kilka raportów może opisywać tę samą pauzę.")
chart("Walka i interakcje XEL",0,109,12,[
    ("Nieznana broń · gracz","leonida_sync_unknown_player",pink),("Nieznana broń · pozostałe","leonida_sync_unknown_object",amber),
    ("Nieudana ponowna próba przeszukania","leonida_sync_street_retry",violet),("Zablokowane wsiadanie","leonida_seat_stuck",blue)],
    "Odmowy są raportowane zbiorczo. Brak dopasowania celu przeszukania lub przerwanie interakcji może dać ten sam wpis. Odrzucenie nie identyfikuje konkretnego ciosu.")
chart("Dostępność odczytów u klientów",12,109,12,[
    ("Zgłoszeni","leonida_sync_api_clients",blue),("Wspólne auta","leonida_sync_api_bridge",pink),
    ("Kierowcy","leonida_sync_api_nearby",amber),("Kadr","leonida_sync_api_camera",aqua)],
    "Ostatni odczyt w minucie. Sprawdzamy obecność potrzebnych funkcji. Powiązanie konkretnego auta może nadal być niedostępne.")
row("07    /    Skuteczność korekt i obrażenia od pięści",117)
chart("Pierwszy impuls · wynik i powody pominięcia",0,118,12,[
    ("Wysłany","leonida_sync_gate_kick_sent",aqua),("forward","leonida_sync_gate_kick_forward",blue),
    ("path_car","leonida_sync_gate_kick_path_car",violet),("collision","leonida_sync_gate_kick_collision",pink),
    ("ahead","leonida_sync_gate_kick_ahead",amber)],
    "Najczęstsze kody kick_gate w traffic_stall. Ograniczenia bezpieczeństwa mogą wstrzymać impuls. Pomijamy rzadsze kody, więc suma może być mniejsza od liczby zacięć.")
chart("Ruch auta po serii impulsów",12,118,12,[
    ("Serie zakończone","leonida_sync_burst_ends",blue),("Błąd zmalał","leonida_sync_burst_better",aqua),
    ("Ruch <0,5 m i błąd wzrósł","leonida_sync_burst_worse_still",pink)],
    "Porównanie gap_before_m i gap_after_m wewnątrz jednego traffic_burst_end. Zakończenia i początki mogą należeć do różnych minut lub zostać pominięte przez limit raportów.")
chart("Prędkość kopii na końcu korekty",0,126,12,[
    ("Źródło ≥5 m/s","leonida_sync_carry_ends",blue),
    ("W tym kopia <1 m/s","leonida_sync_carry_still",amber)],
    "Końcowy odczyt prędkości w vehicle_carry_end. Odczyt dotyczy jednej chwili i nie rozstrzyga o dalszym ruchu.")
chart("Pięści · największy spadek HP",12,126,12,[
    ("Utrata HP","leonida_sync_bare_peak",pink)],
    "Maksymalna różnica między HP sprzed trafienia i minimum w krótkim oknie po nim. Tylko weapon=bare, bez nakładających się zdarzeń i pobliskiej odmowy. Pusta seria oznacza brak takiej próbki.")
row("08    /    Zacięcia aut NPC · ponowna kontrola kopii",134)
when=" Przyrost w minucie odebrania raportu. Powtórne odczyty statusu są pomijane. Po restarcie i przy braku danych mogą wystąpić przerwy."
chart("Czy kopia nadal pozostaje w tyle?",0,135,12,[
    ("Ponowne kontrole","leonida_sync_replica_retry",blue),
    ("Utrzymany błąd","leonida_sync_replica_repeatgap",pink),
    ("Kryteria ustąpiły","leonida_sync_replica_clear",aqua)],
    "Pierwsza próbka wymaga ruchu u źródła, błędu ≥12 m i kopii <1 m/s w promieniu 80 m. Kolejna kontrola następuje po 1,1–1,95 s. Zmiana warunków nie gwarantuje pełnej zgodności. Wynik może przypaść w innej minucie."+when)
chart("Kierowcy NPC · potwierdzenie obu klientów",12,135,12,[
    ("Zapytania do pary","leonida_sync_replica_checks",blue),
    ("Potwierdzone","leonida_sync_replica_confirmed",aqua)],
    "Tylko tymczasowi kierowcy uliczni po kolejnym zacięciu i przy błędzie co najmniej 24 m. Oba klienty muszą w ciągu 280 ms potwierdzić, że oba miejsca są poza kadrem. Brak potwierdzenia wstrzymuje działanie."+when)
chart("Wycofanie kierowcy z ruchu",0,143,12,[
    ("Silnik potwierdził","leonida_sync_replica_retired",aqua),
    ("Odmowa lub błąd","leonida_sync_replica_refused",pink)],
    "Wynik prośby o wycofanie tymczasowego kierowcy NPC. Nie mierzy odtworzenia auta ani jego pozycji na ekranie. Maksymalnie jedna próba co 45 s."+when)
chart("Zacięcia i korekty w tej samej minucie",12,143,12,[
    ("Zacięcia ruchu","leonida_sync_stall_ambient_shared + leonida_sync_stall_npc_copy",amber),
    ("Korekty silnika","leonida_vehicle_recoveries",blue),
    ("Utrzymany błąd","leonida_sync_replica_repeatgap",pink)],
    "Zestawienie niezależnych liczników dla całego serwera. Kilka zacięć może dotyczyć jednego auta. Wspólna minuta nie oznacza wspólnego obiektu."+when)
row("09    /    Celowanie i pięści · odczyty po stronie graczy",151)
chart("Celowanie · drugi odczyt po 170 ms",0,152,12,[
    ("Punkt pojawił się","leonida_sync_action_aimlate",aqua),
    ("Nadal brak punktu","leonida_sync_action_aimstillmissing",pink),
    ("Punkt zniknął","leonida_sync_action_aimended",amber)],
    "Dwa odczyty u tego samego obserwatora. Zanik punktu może być normalnym zakończeniem celowania. Brak punktu w obu próbkach wymaga porównania z liczbą kontroli celowania w sekcji 01."+when)
chart("Nagłe zmiany kierunku celowania",12,152,12,[
    ("Zmiana ≥100°","leonida_sync_action_aimturn",pink),
    ("Pierwsze odczyty","leonida_sync_aim",blue)],
    "Najkrótszy kąt między dwoma kierunkami do punktu celowania po około 170 ms. Nie mierzy obrotu modelu. Pierwsze odczyty pochodzą z 15-sekundowych raportów, a zmiany kierunku mogą dotrzeć później."+when)
chart("Pięści · wejście w walkę i reakcja gry",0,160,12,[
    ("Sygnały ataku","leonida_sync_action_attempt",blue),
    ("Stan walki aktywny","leonida_sync_action_native",aqua),
    ("Odczyt niedostępny","leonida_sync_action_unknown",amber)],
    "Odseparowane w czasie sygnały nieuzbrojonego ataku pieszo w strefie 0. Gra jest pytana o stan walki w chwili wejścia i po około 110 ms. To nie jest liczba wymierzonych ciosów."+when)
chart("Pięści · dopasowanie do zdarzenia trafienia",12,160,12,[
    ("Zdarzenie w oknie","leonida_sync_action_paired",aqua),
    ("Bez dopasowania","leonida_sync_action_noimpact",amber),
    ("Zgłoszono ≥100 obrażeń PvP","leonida_sync_action_large",pink)],
    "Jedno dopasowanie czasowe na sygnał ataku, także przeciw obiektowi. Brak obejmuje chybienia i opóźnienia. Zgłoszenie dużych obrażeń gracza można porównać ze spadkiem HP w sekcji 07. Brak podstaw do wyliczenia skuteczności ciosów."+when)
for panel in panels:
    if panel["type"]=="timeseries":
        panel["fieldConfig"]["defaults"]["custom"]["lineInterpolation"]="stepAfter"
        panel["fieldConfig"]["defaults"]["custom"]["showPoints"]="auto"
        panel["maxDataPoints"]=1800
publish("sync","Leonida RP · synchronizacja ruchu, widoczność NPC, celowanie, walka i uszkodzenia pojazdów.")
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
guide("Dostarczenie aktualizacji i stan pojazdów",
      "**Sekcja 00** pokazuje bieżące dane z VPS. Sprawdź najpierw obecność graczy i liczbę odczytów. "
      "**Sekcje 01–03** wymagają eksportu raportów FasterMP w schemacie 1. "
      "Obejmują ostatnią pełną minutę odbioru. Próg 300 ms dotyczy wieku obserwacji. "
      "Brak eksportu pozostawia luki w tych wykresach.")
def met(key):
    return "leonida_sync220_"+key

def group220(title,x,y,entries,desc,unit="short",dec=0):
    chart(title,x,y,12,[(name,met(key),color) for name,key,color in entries],desc,unit,dec=dec)

stat("Stan eksportu",0,4,met("status"),"Stan bieżącego pliku na komputerze z kolektorem.",w=6,
     maps={0:("Brak eksportu",muted),1:("Dane dostępne",aqua),2:("Nieaktualny",amber),
           3:("Błąd formatu",pink),4:("Pusta minuta",muted)})
stat("Raporty",6,4,met("reports"),"Obejmuje również raporty końcowe. Liczba raportów nie odpowiada liczbie graczy.")
stat("Końcowe",10,4,met("final"),"Pozostała część interwału po zakończeniu sesji.")
stat("Z pomiarem hosta",14,4,met("host_reports"),"W co najmniej jednym z trzech etapów hosta jest próbka.",w=6)
stat("Build VPS",20,4,"leonida_build","Niezależny odczyt z Leonidy. Sam build nie potwierdza obsługi pomiaru.")
row("01    /    Ruch i przerwy w grze",7)
motion=[("Pieszo","foot",aqua),("W pojeździe","vehicle",blue),("Postój","idle",muted)]
chart("Obserwacje starsze niż 300 ms",0,8,12,[
    (name,"100 * "+met(k+"_stale")+" / ("+met(k+"_samples")+" > 0)",c)
    for name,k,c in motion],"Odsetek w obrębie jednej grupy. Brak próbek pozostawia lukę. "
    "Ruch oznacza prędkość powyżej 0,5 m/s. Pominięto nieaktywne klatki i nieznany stan gracza.",
    "percent",dec=2,top=100)
group220("Liczba obserwacji stanu",12,8,[(n,k+"_samples",c) for n,k,c in motion]+[
    ("Gra nieaktywna","inactive",amber),("Brak klasyfikacji","unclassified",violet)],
    "Nie sumuj kolejnych odczytów tej samej minuty. Brak klasyfikacji obejmuje też stan martwego gracza.")
group220("Przerwy dłuższe niż sekunda",0,16,[("Aktywna gra","gap_running",pink),
    ("Ładowanie","gap_loading",blue),("Zegar zatrzymany","gap_stopped",amber),
    ("Stan nieznany","gap_unknown",muted)],"Kategorie wynikają z zegara gry i stanu ładowania.")
group220("Najdłuższa przerwa podczas aktywnej gry",12,16,[("Maksimum","gap_max_ms",pink)],
    "Najdłuższa zmierzona przerwa ponad sekundę, gdy zegar gry działał. Górna granica to 60 s.","ms")
group220("Klatki według stanu gry",0,24,[("Aktywne","frames_running",aqua),("Ładowanie","frames_loading",amber),
    ("Zatrzymane lub nieznane","frames_other",muted)],"Suma obserwowanych klatek z raportów, bez przeliczania na FPS.")
group220("Pokrycie pomiarami",12,24,[("Raporty","reports",blue),("Z pomiarem hosta","host_reports",aqua),
    ("Nieznany build hosta","unknown_host",amber),("Końcowe","final",violet)],"Źródła mogą się pokrywać. "
    "Wymagany build serwera nie wystarcza do ustalenia faktycznej wersji.")
row("02    /    Etapy dostarczania aktualizacji",32)
stages=[("Odstęp wysyłania","sender",violet),("Odstęp odbioru","ingress",blue),("Kolejka hosta","host_queue",amber),
        ("Polecenia klienta","command",aqua),("Datagramy klienta","client_queue",pink),
        ("Odbiór → odczyt w grze","render",green),("RTT","rtt",blue)]
for i,(title,part) in enumerate([("Odstępy stanów",stages[:2]),("Kolejki",stages[2:5]),("Odbiór i RTT",stages[5:])]):
    for x,suffix,label in ((0,"mean_ms","średnia ważona"),(12,"max_ms","maksimum")):
        group220(title+" · "+label,x,33+i*8,[(n,k+"_"+suffix,c) for n,k,c in part],
            "Każdy etap ma własną liczbę próbek. Czasy są ograniczone do 60 s. Kolejka uwzględnia też usunięte datagramy. "
            "Odczyt w grze oznacza pierwszą obserwację w statystykach. Różnice między zegarami nie mierzą opóźnienia w jedną stronę.",
            "ms",2)
for x,title,part in ((0,"Próbki z hosta",stages[:3]),(12,"Próbki klienta",stages[3:])):
    group220(title,x,57,[(n,k+"_samples",c) for n,k,c in part],
             "Host wymaga uzgodnionego WS_SYNC_TIMING. Brak próbek nie oznacza zerowego opóźnienia.")
row("03    /    Pojazdy, miejsca i przekazanie kontroli",65)
for i,(title,part) in enumerate([
    ("Identyfikacja i wczytywanie",[("Brak pojazdu","missing"),("Niejednoznaczny","ambiguous"),
        ("Inny model","model_mismatch"),("Model","model_pending"),("Kolizje","collision_pending"),("Streaming","stream_pending")]),
    ("Odczyty miejsc",[("Nieznane","seat_unread"),("Zajęte przez inną osobę","occupied"),
        ("Wolne","empty"),("Potwierdzone","confirmed")]),
    ("Oczekiwanie na zajęcie miejsca",[("Kierowca","driver_wait"),("Pasażer","passenger_wait"),
        ("Animacja wsiadania","entry_animation")]),
    ("Właściciel i wersja stanu",[("Zmiana właściciela","owner_change"),("Nowa epoka","epoch_change"),
        ("Odrzucona epoka","epoch_mismatch")])]):
    group220(title,(i%2)*12,66+(i//2)*8,[(n,"car_"+k,c) for (n,k),c in zip(part,[blue,amber,pink,aqua,violet,green])],
        "Wartości z kolejnych obserwacji mogą dotyczyć tego samego pojazdu. Słaby odczyt miejsca nie jest dowodem, że miejsce jest wolne.")
# Keep the existing interval panel IDs stable for links and annotations.
for p in panels:
    if p["gridPos"]["y"] >= 7:
        p["gridPos"]["y"] += 17
row("00    /    Dane z VPS · dostępne niezależnie od eksportu 220",7)
chart("Gracze i przerwy w aktualizacjach",0,8,12,[
    ("Gracze online","leonida_players_online",aqua),
    ("Klatka ≥250 ms","leonida_sync_frame250",pink),
    ("Oczekiwanie ≥250 ms","leonida_sync_wait250",blue)],
    "Liczba graczy pochodzi z bieżącego odczytu. Pozostałe serie liczą raporty z przerwą w zakończonej minucie. "
    "Jedna pauza może pojawić się w kilku raportach. Brak raportów przy pustym serwerze jest normalny.")
chart("Auta NPC · odchylenie kopii i celu",12,8,12,[
    ("Kopia P95","leonida_sync_trace_p95_peak",pink),
    ("Cel P95","leonida_sync_target_p95_peak",aqua)],
    "Niezależne maksima P95 z raportów veh_trace zawierających przynajmniej 20 ocenionych próbek. "
    "Długotrwałe odchylenie kopii może też wynikać z odłożonej korekty.",unit="lengthm",dec=2)
chart("Celowanie · punkt i zmiana kierunku",0,16,12,[
    ("Odczyty","leonida_sync_aim",blue),
    ("Brak punktu","leonida_sync_missing",amber),
    ("Zmiana ≥100°","leonida_sync_action_aimturn",pink)],
    "Dwa kierunki do punktu celowania są porównywane po około 170 ms. Zmiana może dotrzeć w kolejnej minucie. "
    "Ocenę obrotu modelu trzeba przeprowadzić osobno.")
chart("Walka wręcz · sygnały i kontakty",12,16,12,[
    ("Sygnały ataku","leonida_sync_action_attempt",blue),
    ("Dopasowano zdarzenie","leonida_sync_action_paired",aqua),
    ("Bez dopasowania","leonida_sync_action_noimpact",amber)],
    "Dopasowanie czasowe może dotyczyć obiektu. Brak dopasowania obejmuje też chybienia i opóźnienia. "
    "Nie obliczaj z tych liczb skuteczności ciosów.")
panels.sort(key=lambda p:(p["gridPos"]["y"],p["gridPos"]["x"]))
publish("sync220","Punkt odniesienia z VPS i raporty interwałowe FasterMP. Ruch, zegar gry, opóźnienia i miejsca w pojazdach.")
