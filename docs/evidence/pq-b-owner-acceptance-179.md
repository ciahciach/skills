# #179: odbiór kopii Power Query B

**179-H1, 2026-12-04: przyjęta przez właściciela `ciahciach`.** Po jego osobistym `accept` agent odczytał lokalne pokwitowanie w trybie tylko do odczytu (`RECEIPT PASS`). Jest to późniejsza decyzja o odbiorze: `NOT_ACCEPTED` w [raporcie wykonania B w sandboxie #10](https://github.com/ciahciach/pq-integration-sandbox/issues/10#issuecomment-7376011538) opisuje stan w chwili zapisu tamtego raportu.

## Dowód odbioru

| Pole | Wartość |
| --- | --- |
| Zgłoszenie | [ciahciach/skills #179](https://github.com/ciahciach/skills/issues/179) |
| Zlecenie | `3ba9faf7b4c0d1ecfdfa2ff6150e9716870af71aee8886f7f77f15c3fdc3ea28` |
| SHA-256 zapisanego raportu B (UTF-8, LF) | `f903d0fc5961f6f9c545c72f0550d0d22ca4c3a64a04679577f4cee9cbf07a6e` |
| SHA-256 faktycznych bajtów kopii B | `1b7a36c2751ae663f02b9b7525d1748f6cbe03ca0efb1e11e2726df9b1955ad0` |
| Rewizja narzędzia odbioru | `80abc7d546ff43b303a5781eeb29537ca972aa92` |
| Historyczna rewizja wykonawcy B | `1c26840afc9504a18b7b9927b4dfd3fcff2b7260` |
| Ostatnia zmiana zarządzanej logiki na pierwszym rodzicu `main` sandboxu | `e0f2f41a7910eaf6ed667359715ed66526b35664` |

Przed odbiorem agent sprawdził właściwy checkout sandboxu, aktualną rewizję zarządzanej logiki, publikację dowodu A przed scaleniem zlecenia B i jego dalszą obecność na `main`, SHA-256 lokalnego wejścia A oraz prywatne rekordy i bajty oryginalnej kopii B. Po odbiorze agent porównał pokwitowanie z tym samym zleceniem, raportem i kopią oraz ponownie sprawdził bajty B i rewizję zarządzanej logiki. Nie stwierdził aktywnej blokady strukturalnej.

## Przebieg HITL

- Pierwsze przekazanie błędnie przenosiło na właściciela ponowne sprawdzenie checkoutu i uruchomienie technicznego preflightu. Właściciel musiał doprecyzować, że te kroki ma wykonać agent, a człowiek ma dostać do porównania tylko właściwą kopię B.
- Po ponownym preflighcie agent wskazał dokładnie tę kopię w Eksploratorze, bez otwierania Excela. Właściciel otworzył ją ręcznie i musiał dopytać, na co patrzeć. Oczekiwany widok należało podać od razu: dwie tabele na arkuszu `Odbior`, w udokumentowanych zakresach `B5:B6` i `E5:E6`, z zachowanymi wynikami sprzed odświeżenia. Kontrola wizualna nie sprawdza wykonania nowej logiki M. Właściciel potwierdził zgodność widoku i osobiście wykonał `accept`.
- Przy następnym odbiorze agent sam sprawdza stan i skróty, wskazuje dokładny artefakt oraz podaje krótki wzorzec porównania i instrukcję zamknięcia bez odświeżania i bez zapisu. Człowiek porównuje widok, podejmuje decyzję i osobiście wykonuje `accept`; agent odczytuje pokwitowanie. Potwierdzenie wyglądu nie jest zgodą na zapis decyzji przez agenta.

## Granice techniczne

- CLI `inspect` może zainicjalizować strukturalną bazę SQLite i nie sprawdza świeżości ani bajtów kopii. Preflight użył istniejących walidatorów bramki bez jej zapisującego konstruktora; bazę odbioru odczytano dopiero po osobistym `accept`, bez zapisu.
- Pierwszy odczyt zatrzymał się na dodatkowym, błędnym założeniu, że kopia B musi znajdować się wewnątrz katalogu stanu zleceń. Kod przypiętego wykonawcy alokuje wynik w osobnym prywatnym katalogu poza Git. Sprawdzono oryginalną lokalizację z rekordu wykonania według tego kontraktu, wraz z ACL i SHA-256, bez przenoszenia ani odtwarzania pliku.
- Brak oryginału, niezgodny skrót lub nieaktualna rewizja oznaczają STOP, nie wznowienie B. Odbiór nie daje prawa do zapisu strukturalnego. Taki zapis wymaga osobnej blokady, ponownej kontroli aktualnej bazy oraz zakwalifikowanego adaptera. Nie wykonano zmiany strukturalnej, nie zmieniono `sync` i nie prowadzono odbioru wydanej paczki w #70.
