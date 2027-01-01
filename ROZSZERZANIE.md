# Jak dodać test

## Pierwszy scenariusz w pięć minut

Poniższy przykład sprawdza, czy opóźniona odpowiedź drugiego gracza może spowodować usunięcie ulicznego kierowcy. Dla każdej próby buduje ten sam stan wejściowy. Zmienia tylko czas odpowiedzi.

1. W katalogu `luau/extensions` utwórz plik `test_opoznienie.py`. Nazwa musi pasować do `test_*.py`.
2. Wklej kod. Uruchom `python run.py luau --filter "latency demo"` z głównego katalogu.
3. Zmień na chwilę wynik oczekiwany dla 310 ms na 1. Sprawdź, czy tylko ten wariant zgłasza błąd i proces zwraca kod różny od zera. Przywróć 0 i uruchom cały zestaw.

```python
for ms, expected in [(90, 1), (270, 1), (290, 0), (310, 0)]:
    verify(f"latency demo / {ms} ms", replica8 + f"""
local car = trigger(51, "driver")
assert(keys[1] and keys[1] == keys[2])
ack(2, keys[2], true)
assert(#removed == 0)
T += {ms} / 1000
ack(1, keys[1], true)
assert(#removed == {expected})
if #removed == 1 then assert(removed[1] == 51) end
""")
```

Próg w tym wydaniu wynosi 280 ms. Przed sprawdzeniem granicy co do milisekundy ustal, jak kod reprezentuje czas i czy dopuszcza równość. Przesunięcie o 10 ms w obie strony pozwala uniknąć przypadkowego wyniku przez zaokrąglenie zmiennoprzecinkowe.

## Co robi runner

`luau/harness.py` wczytuje kolejno `regression.py`, `tests.py`, `cases.py`, `cases6.py`, `cases7.py`, `cases8.py` i `replay.py`. Część plików rozwija środowisko utworzone we wcześniejszym etapie. Na końcu każdy plik rozszerzeń otrzymuje własną kopię słownika dostępnych nazw. W jednym rozszerzeniu nie polegaj na zmiennych utworzonych przez inne rozszerzenie.

`verify(nazwa, kod)` rejestruje gotowy tekst programu. Każda nazwa musi być unikalna. Po filtracji runner sprawdza składnię źródeł i uruchamia każdy scenariusz w osobnym procesie Luau z limitem 30 s. Jeden błąd wykonania nie zatrzymuje pozostałych scenariuszy. Błąd składni, błąd rejestracji lub pusty filtr dopasowań kończy uruchomienie niepowodzeniem. Rozszerzenia wykonują kod Python z prawami użytkownika. Przeglądaj je przed uruchomieniem.

| Nazwa | Do czego służy |
|---|---|
| `shared` | Zegar `T` w sekundach, gracze `people`, zdarzenia `cb`, komendy, interwały `timers` w ms, `hooks` i przechwycony wydruk `records`. Źródło w `shared.luau`. |
| `traffic`, `traffic2` | Gęstość, liczba zapisów `edits`, okna czasu `window()`, zdarzenia `burst()`. Druga wersja dodaje metadane obiektów. |
| `server`, `plate`, `menu` | Testy serwera, tablic albo menu pojazdu. Każdy tekst zawiera już własne atrapy. |
| `v5`, `observing`, `replica8` | Ruch pojazdów, pomiar z drugiego klienta i potwierdzanie operacji. `trigger()` przygotowuje próbę, `ack()` podaje odpowiedź, `removed` przechowuje operacje. |
| `client216`, `local8` | Odczyty klienta, widoczność, celowanie, walka i opóźnione wywołania. |
| `luau("zasób/plik")` | Odczytuje `luau/work/zasób/plik.luau`. Dla nowego zasobu przygotuj atrapy jego API, dodaj kod wewnątrz `do ... end`, potem asercje. |

Samo przesunięcie `T` nie wykonuje timerów. Wywołaj np. `timers[250]()`. Testuj zarówno to, co ma się wydarzyć, jak i brak skutku ubocznego. Przykład w `test_permissions.py` ustawia stan przeciwny do żądanego, sprawdza odmowę dla gracza oraz sukces administratora.

Aby obejrzeć program wraz z numerami wierszy błędu, wykonaj `python run.py --filter "latency demo / 310" --dump proba.luau`. Plik musi być nowy. Do diagnostyki w Luau używaj `stdout(...)`, bo `print` zapisuje do tablicy testowej.

## Jak budować kolejne przypadki

1. Opisz obserwację oraz najmniejszy mierzalny objaw, np. „po jednym błędzie odczytu szyba na tej samej kopii nie zostaje ponownie sprawdzona”.
2. Ustal deterministyczny czas, właściciela, model, zasięg, zajętość i kolejność zdarzeń. Zapisz oczekiwany stan początkowy. Dodaj kontrolę pozytywną.
3. Oddzielnie zmieniaj warunki. Przy zdarzeniach sieciowych sprawdź duplikat, odwrotną kolejność, spóźnienie, rozłączenie, ponowne użycie ID, zmianę właściciela i brak odczytu. Przykład generowania wariantów jest w pętli `final recheck` w `cases8.py`.
4. Sprawdź efekt na wyjściu, limit powtórzeń i powrót do stanu normalnego. Sprawdź również, czy inny obiekt i ręczna zmiana administratora pozostały nietknięte.
5. Odtwórz problem na starej wersji, następnie użyj tych samych asercji po poprawce. Zapisz wersje, wynik przed i po oraz ograniczenia. Uruchom też cały zestaw.

## Replay i przepływ danych

W `luau/data` każdy wiersz ma względny czas w pełnych sekundach, numer obserwatora 1 lub 2 i treść zdarzenia. Przykład formatu to `2 1 ev=traffic_stall src=npc_copy car=101 gap_m=20.0`. Numer obiektu musi być spójny w całej sekwencji. W pierwszym zbiorze 216 jest też próbka z czasu −1 s względem początku okna.

Do nowych prób użyj syntetycznych zdarzeń. Skopiuj plik danych pod nową nazwę i dodaj go z oczekiwaną liczbą wierszy do listy w `replay.py`. Zachowaj kolejność w obrębie sekundy. Każdy nowy ślad daje pięć wariantów. Dodaj do swojego scenariusza oczekiwane liczby zmian lub przyczyn, bo sam powrót do poprzedniej gęstości nie dowodzi prawidłowej reakcji. Pliki 212 i 216 są niezależne. Pierwszy ma własny scenariusz w `regression.py`.

`flow.py` łączy 32 symulowanych klientów z dwoma skryptami serwera i parserem Pythona. Dla nowej metryki dodaj sygnał w źródle, obsługę w `monitor/probe.py` i dokładny wynik w słowniku w `flow.py`. Powtórzone liczniki narastające wymagają różnicy między odczytami i obsługi restartu. Dla raportów interwałowych 220 sumuj rozłączne okna i zachowaj maksimum dla wartości szczytowych.

## Monitor i wykresy

- Nowy `monitor/test_*.py` może używać zwykłego `unittest.TestCase`. Runner uruchomi go automatycznie. Sprawdź poprawny rekord, niekompletny rekord, duplikat, brak próbki i reset. Brak danych i zero mają inne znaczenie.
- Eksperymentalne raporty trafiają do `monitor/preview/events.py`. Zmień tam parser, a w `build.py` definicję panelu. Uruchom `python -B monitor/preview/build.py` i `python run.py preview`. Generator odtwarza lokalne `probe.py`, `probe.diff` i JSON pulpitu.
- Główne pulpity generuje `python -B monitor/dashboard.py`. Po zmianie zapytań zaktualizuj dane i oczekiwane wyniki w `monitor/generate_promql.py`, potem uruchom ten skrypt i `python run.py promql`. Obecna funkcja `case` zna trzy ilorazy i proste nazwy serii. Nowe formuły wymagają własnego wyniku referencyjnego.
- Gdy zmieniasz format 220, sprawdź jednocześnie test Rust `real_sync_payload_contract` i `test_rust_fixture` w Pythonie. Przechowuj wyłącznie przykładowy raport z testu.

## Rozszerzanie Rust

Przygotuj katalog zgodnie z README. W `mods/sixm/src` zacznij od `damage/part_tests.rs`, `plate_tests.rs`, `door_watch_tests.rs`, `road_copies/drive_tests.rs`, `aim_replication_tests.rs` lub `fight_contacts.rs`. Dodaj funkcję z `#[test]` i nazwą zaczynającą się od `sync_recovery_` lub `sync_regression_`. Nowy moduł podłącz przez `#[cfg(test)] mod ...;`. Runner używa filtrów nazw, więc nie wymaga listy każdej funkcji.

W testach czasu przekaż jawny `Instant` i przesuwaj go o `Duration`. Dla błędu odczytu przygotuj odpowiedź atrapy, włącz błąd na jedną próbę, odczytaj listę wywołań, wyłącz błąd i wykonaj następne kroki na tej samej kopii. Oddziel przypadek utraty uprawnienia do zapisu. Nie czekaj na zegar systemowy.

Przykładowe uruchomienie w przygotowanym drzewie to `cargo test --locked -p sixm --lib sync_recovery -- --test-threads=1`. Zawsze sprawdź, czy filtr znalazł przypadki. Dla nowej rodziny testów rozszerz słownik `RUST` w `run.py` o filtr i minimalną liczbę testów.

Aby przekazać kolejne zmiany jako łatkę, porównuj tylko pliki źródłowe z czystym wariantem przygotowanym dla tej samej rewizji. Katalog utworzony przez `prepare.py` ma pustą historię Git. Przed zmianami możesz lokalnie zatwierdzić wyłącznie początkową zawartość `mods/sixm/src` jako punkt odniesienia. Użyj `git add -N` dla nowych plików, a potem `git diff --output=../nowe.patch -- mods/sixm/src`. Dołącz nazwę łatki do odpowiedniego profilu w `rust/prepare.py` i sprawdź go na świeżej kopii.

## Próba z dwoma graczami

Własny serwer testowy, dwie instancje klienta, te same pozycje i trasa na bazie i po zmianie. Zamień role właściciela oraz obserwatora. Zanotuj widoczność, czas, utratę pakietów, zgodność kopii i efekt po zmianie właściciela. Dla zmian sieciowych powtórz próbę ze starszym klientem w obu kierunkach. Do oceny ciosu, pozy i widocznego przeskoku potrzebna jest obserwacja obu graczy. Wynik opisz osobno od testów offline.

