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
    d.guide("Synchronizacja kopii · pomiary eksperymentalne",
      "Okna minutowe sumują obserwacje klientów. Brak danych oznacza brak pełnego raportu. "
      "Jedna postać widoczna u kilku graczy daje kilka obserwacji. Pomiar w kadrze wymaga potwierdzenia widoczności i położenia na ekranie. "
      "Nie potwierdza narysowania klatki ani braku przeszkód.")
    def chart(title,x,y,stem,items,note):
        palette=[d.aqua,d.blue,d.amber,d.pink,d.violet,d.muted]
        d.chart(title,x,y,12,[(label,"leonida_sync_"+stem+"_"+key,palette[j]) for j,(label,key) in enumerate(items)],note)
    for i,(stem,name) in enumerate([("first_car","Auta"),("first_ped","Piesi")]):
        x=i*12
        chart(name+" · pierwsza obserwacja w kadrze",x,4,stem,[
            ("Do 5 m","near5"),("5–10 m","from5to10"),("10–20 m","from10to20"),
            ("Ponad 20 m","over20"),("Brak pozycji","unlocated")],
            "Rozłączne zakresy. Do czterech kopii na klatkę łącznie. Pierwsza próbka może być późniejsza niż moment pojawienia się w kadrze.")
        chart(name+" · gotowość kolizji w pierwszej obserwacji",x,12,stem,[
            ("Załadowana","ready"),("Brak odczytu","unknown"),("Niezaładowana","late")],
            "Stan kolizji terenu wokół obiektu w pierwszej próbce w kadrze. Brak odczytu jest osobną kategorią.")
        chart(name+" · czas do pierwszej obserwacji",x,20,stem,[
            ("Poniżej 250 ms","under250"),("250–999 ms","under1000"),("1–3 s","under3000"),("Od 3 s","over3000")],
            "Od przyjęcia lokalnego kandydata. Obejmuje czas poza kadrem, więc nie mierzy samej sieci.")
        chart(name+" · etapy tworzenia kopii",x,28,stem,[
            ("Kandydat","admit"),("Przypisanie","bound"),("W kadrze","screen"),("Kolizja","coll"),("Limit śledzenia","cap")],
            "Etapy mogą wypaść w różnych minutach. Limit pokazuje liczbę raportów z przekroczeniem 256 śledzonych obiektów.")
    chart("Zamachy · rozpoznany cel",0,36,"npc",[
        ("Gracz","peer"),("Wspólny NPC","npc"),("Nieaktualny","stale"),("Brak mapowania","unknown"),("Bez celu","empty")],
        "Wizualne sygnały zamachu po stronie wykonującego. Identyfikator NPC pozostaje lokalny.")
    chart("Ciosy · odczyt u właściciela NPC",12,36,"npc",[
        ("Zgłoszone","proposed"),("Spadek HP","hp_drop"),("Bez spadku","no_drop"),
        ("Brak odczytu","unread"),("Błąd wywołania","call_failed"),("NPC niedostępny","absent")],
        "Zgłoszenia obserwatora i wyniki klienta sterującego ulicznym NPC nie są parowane. Odczyt HP następuje od razu. Nie obliczaj z tych liczb skuteczności ciosów.")
    model=dict(d.dashboard,panels=d.panels,title="Leonida RP · diagnostyka kopii (wersja lokalna)",uid="leonida-replica-lab",links=[],version=1,
               description="Pomiary klienta eksperymentalnego. Piesi, pojazdy i walka wręcz.")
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
