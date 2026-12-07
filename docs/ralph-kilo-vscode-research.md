# Ralph: sterowanie sesjami Agent Managera w Kilo VS Code

Stan źródeł: 2026-12-07. Odpowiedź na [Jak skrypt może sterować sesjami Kilo w VS Code?][ticket], bezpośrednie otwarte zgłoszenie badawcze mapy [Ralph dla Excela w Kilo VS Code: pojedyncza iteracja i pętla nocna][map]. Analiza dokumentacji, kodu i zapisanych obserwacji. Nie uruchomiono sesji, prób desktopowych ani Excela.

## Wniosek

Do pilotażu wybrać cienkiego koordynatora **wewnątrz działającego Kilo VS Code**. Operator zleca przebieg w czacie rozszerzenia. Koordynator wywołuje deterministyczny skrypt do wyboru kolejnej dopuszczalnej akcji, korelacji dowodów, limitów i checkpointów. Tylko koordynator wywołuje natywne `agent_manager` z właściwą zgodą. Jest to projektowany podział odpowiedzialności, zgodny z kierunkiem [profilu Kilo w `implement-spec`][profile] i [kontraktem `spawn`][spawn], a nie działający ani zakwalifikowany przebieg. Skrypt nie powinien sam generować ani potwierdzać skutku wywołania hosta.

| Wejście | Co potwierdzają źródła | Granica |
| --- | --- | --- |
| Czat w rozszerzeniu → `agent_manager` | [Oficjalna dokumentacja][am-tool] opisuje start nowych sesji `worktree` lub `local`, odczyt `list` i działania na istniejącym ID. [Agent Manager Workflows][am-workflows] potwierdza wbudowany runtime i rozróżnia sesję zarządzaną od `task`. | Narzędzie jest domyślnie dostępne tylko w rozszerzeniu. Zgody są rozdzielone według działania. Sam kontrakt narzędzia nie dowodzi niezawodnego przebiegu bez operatora. |
| Terminal → Agent Manager otwartego VS Code | W sprawdzonych [instrukcjach Agent Managera][am-tool], [workflow][am-workflows], [referencji CLI][cli] i [integracji powłoki][shell] nie znaleziono wspieranego wejścia z terminala tworzącego i obserwującego sesje **zarządzane przez to rozszerzenie**. | `kilo run`, `serve` i `attach` dokumentują działania CLI, nie rejestrację zarządzanej sesji w otwartym panelu. Setup przygotowuje worktree przed startem; run uruchamia projekt w wybranym kontekście. To nie są wejścia do dyspozycji kolejnych sesji. Jeżeli terminal ma być obowiązkowym punktem startu, potrzebny jest udokumentowany przez Kilo most albo potwierdzenie wsparcia przez producenta. Brak takiego wejścia w przejrzanych źródłach nie jest dowodem jego nieistnienia. |
| Plugin lub SDK | [Dokumentacja pluginów][plugins] opisuje zdarzenia runtime, klienta SDK i eksperymentalne adaptery workspace. | Może to być osobny trop obserwacyjny; zdarzenie `session.idle` ani stworzenie sesji runtime nie dowodzą ukończenia zlecenia, zarządzania sesją przez panel lub wznowienia koordynatora. Opis pluginów nie dokumentuje zewnętrznego startu zarządzanej sesji. |

**Kod nie jest kontraktem integracji.** W przypiętym źródle rozszerzenia `7.8.32` [ServerManager][server] uruchamia dołączony serwer z dynamicznie przydzielanym portem, generuje losowe hasło i zarządza cyklem życia procesu. [Kod orkiestracji][domain] odczytuje też odrębny stan zarządzanych sesji i weryfikuje katalog docelowy. Nie opierać pętli na odkrywaniu portu lub poświadczeń, prywatnym transporcie, emulacji kliknięć ani zapisie do `.kilo/agent-manager.json`. Ten ostatni plik jest stanem UI/odzyskiwania, nie interfejsem startu ani rejestrem przebiegu ([dokumentacja][am-worktrees-location], [profil repo][profile]).

## Sygnały i decyzje koordynatora

Przed wysłaniem zapisać intencję: `run ID`, unikalny `attempt ID`, zlecenie, projekt, oczekiwany checkout, branch i bazę oraz baseline `agent_manager list`, Git i powiązanych PR-ów we wszystkich stanach, jeżeli zlecenie korzysta z GitHuba. Wywołać jeden start na próbę. `worktree` tworzy izolację, `local` tworzy świeżą rozmowę bez nowej izolacji Git. Nie zastępować startu `task` ani `prompt` do istniejącej sesji ([Kilo][am-tool], [`spawn`][spawn]).

| Etap | Co uznać za dowód |
| --- | --- |
| Utworzenie sesji | Nowe `sessionID` i w trybie `worktree` także `worktreeID`, sprawdzone w `list` względem baseline oraz związane z rzeczywistym checkoutem i branchem. Nazwa może otrzymać sufiks. Karta nie dowodzi dostarczenia promptu. |
| Przyjęcie lub kolejka | Potwierdzenie narzędzia dowodzi co najwyżej tego, co zwróciło. Udokumentowany `prompt` jest asynchroniczny: do `busy` lub `retry` trafia do kolejki i nie czeka na wykonanie. Nie utożsamiać tego ze startem zadania. |
| Wykonanie rozpoczęte / zakończone | Wymaga pierwszego potwierdzenia wykonawcy z `attempt ID`, zakresem, checkoutem i branchem, a osobno raportu wyniku z dowodem przypisanym do tej samej próby. `busy`, `idle` i brak błędu nie wystarczą. Ukończenie nie oznacza zweryfikowanej dostawy, merge ani odbioru. |
| `question` / `permission` | `list` rozróżnia je przez `attention`. Pytanie ma odrębne `answer` z dokładnymi opcjami i własną zgodą, a oczekujące permission rozwiązuje się w Agent Managerze. W tym przebiegu zgłosić `HITL wymagany`, z sesją, zablokowanym krokiem i wymaganą decyzją. Nie odpowiadać ani nie zatwierdzać za operatora; wstrzymać pracę zależną. |
| `offline`, timeout lub niepełny receipt | Stan nieznany, nie dowód zatrzymania ani odrzucenia. Zamrozić nowe starty dla tego zlecenia. Odczytać ponownie stan live, porównać marker i ID z baseline, sprawdzić rzeczywiste checkouty, branche (również z sufiksem) i powiązane PR-y. Jednoznaczny wynik zachować bez powtórki. Ponowić tylko w granicach zgody i po potwierdzonym przez hosta odrzuceniu przed utworzeniem oraz wykluczeniu skutków. Pusty `list`, brak PR-u lub niedostępność źródła tego nie dowodzą. W przeciwnym razie `BLOCKED` z warunkiem wznowienia. |

Źródła etapów: [natywne narzędzie][am-tool], [start, dowody i reconciliation w `spawn`][spawn], [profil Kilo w `implement-spec`][profile]. Dla obserwacji po oddaniu sterowania profil przewiduje rzeczywiście wznawiające powiadomienie albo ograniczony zaplanowany recheck, o ile mechanizm jest dostępny i sprawdzony na danym hoście. `board_post` nie budzi odbiorcy ([Kilo Swarm][swarm]); [Session Goals][goals] działa w istniejącej sesji, a aktywny goal po restarcie backendu przechodzi w stan paused. Nie jest więc terminalowym mostem ani dowodem, że nocna pętla się sama wznowi.

## Co wiadomo o Win+L

[Zbadać błąd odczytu blokad Agent Managera i wpływ Win+L][issue132] pozostaje otwarte. Zapisano rozbieżność `offline` kontra działający lub delegujący UI, nieudany `prompt` lub peer reply z `The managed session blockers could not be read` i późniejsze raporty wykonawców. W [przypiętym kodzie][domain] błąd odczytu `permission.list` lub `question.list` blokuje wysłanie przed `promptAsync`; błąd odczytów live może też dać `offline` w overview. Hipoteza walidacji brakujących pól metadanych `grep` jest tropem z tego zgłoszenia, nie ustaloną przyczyną ogólną. Ręczne Stop nie wyjaśnia wcześniejszego zachowania review. Ślad nie izoluje wpływu blokady ekranu od stanu uprawnień, procesu i połączenia ani nie dowodzi dostarczenia promptu czy odzyskania niepewnego startu bez duplikatu. [Preflight wydania][preflight] nie wykonał prób runtime; [końcowy odbiór][acceptance] jest osobnym otwartym zgłoszeniem. [Demonstracja integracji A → B][excel] dotyczy ręcznego startu i nie kwalifikuje ani nocnej orkiestracji, ani operacji Excel przy blokadzie ekranu.

## Minimalny późniejszy dowód

1. Po osobnej zgodzie użyć syntetycznego repo bez Excela. Ustalić wersje Windows, VS Code, rozszerzenia i faktycznie załadowanych skilli. Przy otwartym VS Code i bez uśpienia/hibernacji wykonać tę samą próbę kontrolną z odblokowanym ekranem i w wariancie z `Win+L`. Udokumentować czasy blokady i odblokowania, aktywność procesu, kolejkę i stan UI/narzędzia. Podstawowy przebieg testować bez oczekującej zgody.
2. W każdym wariancie po jednym zleceniu operatora koordynator ma uruchomić **dwie kolejne świeże sesje** z różnymi `attempt ID` i `sessionID`, a w izolowanym wariancie także różnymi worktree i branchami na właściwej bazie. Powiązać dla obu intencję, wynik startu, dowody rozpoczęcia i ukończenia oraz źródło wznowienia koordynatora. Drugi start ma nastąpić po zweryfikowanym wyniku pierwszego, w wariancie nocnym jeszcze podczas blokady, bez ręcznego przełączania, ponownego promptu ani ręcznego wznowienia. Gdy test dotyczy tylko orkiestracji, niezależny syntetyczny ślad wyniku wystarcza; nie zastępuje weryfikacji merge dla zależności w realnym grafie.
3. W osobnych kontrolach wywołać nieszkodliwe natywne pytanie i osobne permission, wykazać rozróżnienie, faktyczne zatrzymanie kroków zależnych i jawne wznowienie po decyzji człowieka. Osobno zasymulować utratę potwierdzenia, porównać Agent Manager, Git i ewentualne PR-y z baseline: dokładnie jedna dopasowana sesja oznacza jej zachowanie bez duplikatu, a niepełny odczyt bez takiego dowodu oznacza `BLOCKED`, nie automatyczne ponowienie. Opublikować wynik i zredagowane dowody per wariant, nie kwalifikować operacji desktopowych przez analogię.

[ticket]: https://github.com/ciahciach/skills/issues/184
[map]: https://github.com/ciahciach/skills/issues/183
[issue132]: https://github.com/ciahciach/skills/issues/132
[acceptance]: https://github.com/ciahciach/skills/issues/70
[excel]: https://github.com/ciahciach/skills/issues/126
[am-tool]: https://kilo.ai/docs/automate/agent-manager#starting-and-orchestrating-sessions-from-chat
[am-workflows]: https://kilo.ai/docs/automate/agent-manager-workflows
[am-worktrees-location]: https://kilo.ai/docs/automate/agent-manager#worktree-location
[cli]: https://kilo.ai/docs/code-with-ai/platforms/cli#cli-reference
[shell]: https://kilo.ai/docs/automate/extending/shell-integration
[plugins]: https://kilo.ai/docs/automate/extending/plugins
[swarm]: https://kilo.ai/docs/automate/agent-manager#kilo-swarm-communication
[goals]: https://kilo.ai/docs/code-with-ai/agents/goals
[server]: https://github.com/Kilo-Org/kilocode/blob/2aa002cc0ab69d89f591f8174631152efa720877/packages/kilo-vscode/src/services/cli-backend/server-manager.ts
[domain]: https://github.com/Kilo-Org/kilocode/blob/2aa002cc0ab69d89f591f8174631152efa720877/packages/kilo-vscode/src/agent-manager/orchestration-domain.ts
[spawn]: https://github.com/ciahciach/skills/blob/3fad4f2dec2ea4e93443dacb149c28cb1e379c66/skills/engineering/spawn/SKILL.md
[profile]: https://github.com/ciahciach/skills/blob/3fad4f2dec2ea4e93443dacb149c28cb1e379c66/skills/engineering/implement-spec/KILO-VSCODE.md
[preflight]: https://github.com/ciahciach/skills/blob/3fad4f2dec2ea4e93443dacb149c28cb1e379c66/docs/evidence/kilo-vscode-acceptance-51.md
