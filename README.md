# Leonida RP i FasterMP · testy synchronizacji

Wydanie z 2 stycznia 2027. Do pierwszego uruchomienia wystarczy Windows x64 i Python 3.11 lub nowszy dostępny jako `python`. Sprawdzone na Pythonie 3.12.10. Rozpakuj cały ZIP, otwórz folder i uruchom **START.cmd** albo w terminalu wykonaj poniższe polecenie.

```powershell
python run.py
```

Zestaw domyślny korzysta z biblioteki standardowej Pythona. Działa bez instalowania pakietów przez pip, bez gry, konta serwera i dostępu do sieci. Narzędzia Luau dla Windows są w `bin`. Własne `luau` i `luau-compile` można wskazać przez zmienną `LUAU_BIN` z katalogiem programów. Na innych systemach potrzebne są lokalne wersje tych narzędzi. Wybierz zwykły tryb Pythona z włączonymi asercjami.

**[Jak rozszerzać testy](ROZSZERZANIE.md)** zawiera gotowy przykład czterech wariantów opóźnienia, opis atrap, diagnostykę błędów i instrukcje dla Rust, replay oraz monitora. Dwa działające przykłady sprawdzania uprawnień znajdziesz w [test_permissions.py](luau/extensions/test_permissions.py).

## Co można uruchomić

| Polecenie | Zakres |
|---|---|
| `python run.py` | Wszystkie poniższe testy offline Luau, flow, monitor i preview |
| `python run.py --list` | Lista zarejestrowanych scenariuszy Luau |
| `python run.py luau --filter "final recheck"` | Kontrole tuż przed wykonaniem operacji na obiekcie |
| `python run.py luau` | 89 pierwotnych scenariuszy i dwa przykłady rozszerzeń. Ruch, celowanie, walka wręcz, gesty, tablice, części pojazdów, menu i uprawnienia |
| `python run.py flow` | 32 symulowanych klientów, dwa skrypty serwerowe, parser metryk i osobny test danych archiwalnych |
| `python run.py monitor` | 28 testów parsera, metryk, pulpitów i raportów 220. Jedna dodatkowa próba z działającymi usługami jest pomijana |
| `python run.py preview` | Trzy testy eksperymentalnych raportów NPC i widoczności. Panel obejmuje 10 wykresów i 45 serii |
| `python run.py promql` | 73 wyrażenia na danych przykładowych. Wymaga programu `promtool` w PATH lub ścieżki w zmiennej `PROMTOOL` |
| `python run.py live` | Opcjonalny odczyt lokalnej Grafany na porcie 3030 i Prometheusa na 9090. Wymaga już działającego monitora Leonidy i załadowanych pulpitów |

Kod wyjścia 0 oznacza powodzenie wybranego zestawu. W domyślnym przebiegu oczekuj `Luau: 91/91 passed`, dwóch wierszy PASS z flow, `Ran 29 tests` z jednym pominięciem i `Ran 3 tests` dla preview. Wynik pojedynczego testu Luau zobaczysz w terminalu. Do zapisania raportu w PowerShell użyj `python run.py *> wynik.txt` i sprawdź `$LASTEXITCODE`.

## Testy silnika Rust

Kod naszych zmian i testów znajduje się w `rust/*.patch` oraz `rust/npc_wire.rs`. Łatki zawierają też funkcje, których zachowanie jest sprawdzane. Potrzebujesz własnej kopii repozytorium [FasterMP](https://git.fastermp.app/FasterMP/FasterMP), Git, toolchainu wskazanego przez `rust-toolchain.toml` i narzędzi Visual Studio C++ dla Windows x64. Główna baza to Rust 1.98.1 i rewizja `f79d0d65812ca735cf321d5f7470335db66039d4`. Podana rewizja musi być dostępna w lokalnej historii. Pierwsze uruchomienie Cargo może pobrać zależności.

Z głównego folderu paczki uruchom poniższe polecenia. Zamień `..\FasterMP` na ścieżkę do swojego repozytorium. Katalog wynikowy musi być nowy. Skrypt pobiera pliki ze wskazanego lokalnego commitu przez `git archive`, tworzy oddzielny katalog i nakłada w nim łatki. Zmiany robocze i historia oryginalnego repozytorium pozostają na miejscu.

```powershell
python rust/prepare.py ..\FasterMP ..\test-core core
python run.py rust --tree ..\test-core
```

Po przygotowaniu drzewa można wielokrotnie powtarzać drugie polecenie. Przy lokalnym cache dodaj `--offline`. Profil core sprawdza 31 przypadków klienta i pięć przypadków prototypu NPC. Generuje też tymczasowy raport 220 i przekazuje go do testów monitora. Samodzielne uruchomienie monitora korzysta z zapisanego raportu `monitor/fixture-220.json`.

| Profil | Baza | Co sprawdza |
|---|---|---|
| `core` | f79d0d65 | 7 wcześniejszych testów sync214, 9 regresji ruchu, celowania i walki, 9 testów ponawiania operacji, 6 diagnostyki i 5 prototypu NPC |
| `lab` | f79d0d65 | 7 eksperymentów z pierwszym widokiem, maską wyposażenia i walką NPC |
| `audit` | f79d0d65 | 7 prób dokumentujących zachowanie pierwotnego kodu. Udane odtworzenie usterki może dać zielony wynik |
| `red` | f79d0d65 | Wcześniejszy zestaw 8 prób bez naprawy. W przebiegu odniesienia 5 wykryło błąd i 3 przeszły. Oczekiwany kod wyjścia jest niezerowy. Sprawdź nazwy nieudanych asercji, aby odróżnić je od błędu kompilacji |
| `compat` | f68abb7f | 9 regresji na wcześniejszym drzewie źródeł związanym z wersją 219 |
| `legacy` | 07609687 | 9 starszych regresji z etapu 9 |
| `base` | f79d0d65 | Czysta baza do porównań, uruchamiana bezpośrednio przez Cargo |

Każdy profil przygotuj w osobnym katalogu. Dla przykładu wykonaj `python rust/prepare.py ..\FasterMP ..\test-lab lab` i `python run.py rust --tree ..\test-lab --profile lab`. Profil red jest starszy o jeden przypadek od aktualnego zestawu recovery. Dla ścisłego porównania przed i po wybierz te same nazwy testów.

Pełne kontrole projektu są dostępne w przygotowanym drzewie. Polecenia wykonaj z jego katalogu głównego.

```powershell
cargo test --locked --no-fail-fast -p larp-net -p sixm-script -p sixm-server -p sixm -- --test-threads=6
python tools/check_docs.py
cargo build --locked --release -p sixm-server -p sixm -p sixm-host
```

Jeżeli pojedynczy test czasowy zawiedzie pod obciążeniem, powtórz go z pełną nazwą, właściwym pakietem oraz `-- --exact --test-threads=1`. Zapisz wyniki obu uruchomień.

## Dane i zakres

- `luau/work` zawiera źródła używane w symulacji etapu 8 dla FasterMP 216 oraz zależności menu i napraw. `luau/base` przechowuje wcześniejszy wariant ruchu. Są to pliki do testów. W paczce nie ma instalatora serwera.
- Trzy ślady replay zawierają 1139, 638 i 795 zdarzeń. Zachowano względne czasy, relacje między obiektami, parametry ruchu i kolejność. Identyfikatory obiektów zastąpiono lokalną numeracją. Nie ma surowych dzienników, danych logowania, baz graczy ani narzędzi dostępu do VPS.
- `monitor` zawiera kod parsera, lokalny stan kolektora i przykładowe pulpity. Pominięto transport SSH oraz usługę sieciową. `preview` działa oddzielnie. Prototyp NPC nie rejestruje pakietu w działającej grze.
- Symulacje sprawdzają logikę i raporty. Widoczność w grze, płynność animacji i zachowanie na realnym połączeniu wymagają osobnej próby z dwoma graczami.
- `SHA256SUMS` pozwala sprawdzić pliki po rozpakowaniu przed własnymi zmianami. `bin/LICENSE` zawiera informację MIT dla Luau i Lua, `luau/work/LICENSE` i `LICENSE.GPL` dotyczą XEL, a `rust/LICENSE` zawiera GPLv3 dla kodu FasterMP. Zachowaj nagłówki autorów i dołączone informacje o licencjach przy dalszym udostępnianiu.

