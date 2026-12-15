# Dieta Udzika — przekazanie projektu 15 grudnia 2026 r.

Wyniki prac po przeniesieniu do Windows znajdują się w [aktualnym statusie](IMPLEMENTATION_STATUS.md) i [raporcie odbioru](docs/raport-koncowy.md). Poniższe przekazanie opisuje punkt wyjścia.

## Polecenie do wklejenia na drugim koncie Codex

> Kontynuuj istniejący projekt Dieta Udzika w otwartym katalogu. Zacznij od AGENTS.md i PRZEKAZANIE_CODEX.md. Przeczytaj MASTERPROMPTtuim.docx, IMPLEMENTATION_PLAN.md, najnowsze wpisy IMPLEMENTATION_STATUS.md i docs/kryteria-akceptacji.md. Najpierw porównaj wymagania z kodem i uzupełnij potwierdzone braki funkcji, potem przejdź do osobnej fazy testów i odbioru. Zacznij lokalnie od zmian grupowych, dopłat i odzyskiwania stanu w Androidzie. Wykonuj kolejne dostępne zadania z listy poniżej. Brak kont zewnętrznych nie blokuje pracy lokalnej. Aktualizuj plan i status po każdym etapie. Rozróżniaj kod, wynik lokalny, symulację usługi i wynik zewnętrzny. Zachowaj istniejące zmiany. Nie publikuj projektu ani nie uruchamiaj płatnych usług bez zgody właściciela. Płatności wyłącznie w P24 Sandbox.

## Jak przejąć pracę

- Na tym samym komputerze otwórz na drugim koncie dotychczasowy katalog PIECZONKA. Na innym komputerze rozpakuj przekazane archiwum do nowego katalogu i otwórz folder z `AGENTS.md`. Nie nadpisuj istniejącej kopii.
- W chwili przeglądu lokalny Git miał pustą historię, brak zdalnego repozytorium i nieśledzone źródła. Nie wykonuj `git clean`. Po sprawdzeniu zawartości przygotuj lokalny commit stanu początkowego. W kopii z ZIP trzeba najpierw zainicjalizować Git. Uzgodnij z właścicielem docelowe repozytorium i zgodę na publikację.
- ZIP zawiera kod, specyfikację, konfigurację przykładową, Gradle Wrapper, testy i dokumentację ze zrzutami. Pomija `.git`, `.env`, lokalne środowiska, dane woluminów, klucze, kompilacje i surowe raporty. Odnośniki do `reports/` i `mobile/app/build/` wymagają odtworzenia wyników. Zachowaj dotychczasowe sekrety, jeśli kontynuujesz na istniejącej instalacji.
- Na nowym stanowisku zacznij od [instrukcji pierwszego startu](START_TUTAJ.md). Skorzystaj z [README](README.md) i [pierwszej konfiguracji](docs/api/uruchomienie.md#uruchomienie-w-docker-compose). Przygotuj Python 3.12, Docker Compose, Android Studio, JDK 25 dla Gradle (poziom Java 17 w aplikacji), SDK 37 i emulator. Po utworzeniu lokalnego `.env` uruchom `docker compose up -d --build`. Sprawdź `init` z kodem 0, `/health/ready`, worker i Mailpit. Skrypt `mobile/acceptance/run_local.py` uruchamia własne API i potrzebuje wolnego portu 8000. Uruchom go osobno od API Compose.
- Zachowaj polski interfejs Kotlin/Compose. FastAPI i PostgreSQL rozstrzygają ceny, daty, uprawnienia i rozliczenia. Oddziel demo od danych klienta. Do integracji bazy używaj PostgreSQL. CI/CD obejmuje tylko backend. Nie umieszczaj sekretów w repozytorium ani w raporcie.

## Punkt wyjścia

W kodzie są już konta i role, katalog ośmiu diet, menu, kalendarz, adresy, zakup, historia, zmiany dostaw, punkty, przedłużenia, P24 Sandbox, poczta, worker, panel administratora i raporty kuchni. Są też konfiguracje Compose, GitHub Actions i Render. [Tabela 98 kryteriów](docs/kryteria-akceptacji.md) opisuje zakres sprawdzenia każdego wymagania. Wpisy historyczne w statusie czytaj od najnowszych.

| Dowód | Wynik i ograniczenie |
|---|---|
| [Odbiór lokalny z 11–13 grudnia](docs/testy.md) | 49 testów backendu z PostgreSQL i Mailpit, 13 JVM i 6 na emulatorze. Łącznie 68 zaliczonych w zestawie podstawowym. Pokrycie Pythona 76,38% przy celu co najmniej 80% w rozdz. 35. |
| [Android](docs/ui/interfejs.md) | Dodatkowe przebiegi w obu motywach przy 150%, także formularze na 320 dp. Potwierdzono zakup punktami, blokadę bliskiej dostawy, zmianę 2000 → 1500 kcal ze zwrotem 8 pkt i przedłużenie z kodem z Mailpit. Link z aplikacji pocztowej wymaga próby. Lint zgłosił 0 błędów i 35 ostrzeżeń. Release zbudowano bez podpisu. |
| Przegląd z 15 grudnia | 69 par metoda HTTP i ścieżka w [OpenAPI](docs/api/openapi.json) ma odpowiedniki w [FastAPI](backend/api.py). Porównanie statyczne nie sprawdza treści odpowiedzi. Przy przekazaniu nie powtarzano testów aplikacji. |

## 1. Przegląd funkcji i poprawki lokalne

- [ ] Porównaj [mapę ekranów](docs/ui/interfejs.md) i kod z rozdz. 3, 7–8, 19–25, 29–30 i 33. Zacznij w `mobile/app/src/main/java/pl/dietaudzika/app/presentation/` od `BatchChanges.kt`, `BatchCancellation.kt`, `SandboxPayment.kt` i odpowiednich ViewModeli. Prześledź zachowanie po wygaśnięciu wyceny, utracie połączenia, powrocie z przeglądarki i odtworzeniu procesu. Sprawdź zachowanie identyfikatora operacji przy ponowieniu. Zapisz konkretne rozbieżności i popraw potwierdzone braki.
- [ ] Sprawdź klienta z API pod kątem ponownego zakupu z aktualną wyceną, historii i ważności punktów, szczegółów zmian posiłków i adresów oraz zapisu CSV administratora. Porównaj stany ładowania, błędu i pustych danych z wymaganiami. Przejrzyj ostrzeżenia Lint, zwłaszcza dotyczące stanu Compose i filtrów linków.
- [ ] Porównaj kontrakt z faktycznymi modelami i obsługą błędów. Swagger korzysta z pliku projektu przez `implemented_contract()`, więc samo wyświetlenie dokumentacji nie potwierdza zgodności. Usuń nieaktualne opisy etapu projektowego po uzgodnieniu kontraktu z implementacją.

## 2. Osobna faza testów i odbioru lokalnego

- [ ] **Backend** — porównaj przypadki z rozdz. 35–36 z [testami](backend/tests). Dodaj testy odświeżenia sesji i wylogowania, błędnego podpisu P24, jednoczesnego anulowania tej samej dostawy przez API i anulowania grupy z rozliczeniem źródeł. Sprawdź także granice dat, wygaśnięcie punktów podczas rezerwacji i ponowne uruchomienie workera. Sprawdź role i własność danych na pozostałych trasach.
- [ ] **Pokrycie** — ostatni pomiar wykazał m.in. 16,33% w `admin_orders.py`, 28,57% w `admin_customers.py`, 36,36% w `loyalty.py` i 46,91% w `payment_settlement.py`. Priorytet mają przypadki rozliczeń, historii, filtrów i uprawnień. Dąż do co najmniej 80% bez sztucznych testów. Zmierz ponownie według [instrukcji](docs/testy.md).
- [ ] **Android** — 11 z 13 testów JVM dotyczy demo. Dwa testy w `AccountApiTest.kt` dotyczą konfliktu HTTP 409 i mapowania historii. Uzupełnij rozdz. 37 dla finalnego klienta o ViewModele, UiState, stan kreatora i sesji, odświeżanie tokenu, walidację, płatności, puste odpowiedzi, błędy HTTP 400/401/403/404/500, brak sieci i przekroczenie czasu oczekiwania.
- [ ] **Testy z urządzeniem** — rozszerz `LocalApiAcceptanceTest.kt` i [program odbiorowy](mobile/acceptance/run_local.py) o zmianę i anulowanie grupy, dopłatę, konflikt wersji, ponowienie, historię portfela, zakup z historii i CSV. Sprawdź w PostgreSQL brak podwójnego księgowania i częściowych zmian grupy. Porównaj wynik raportu kuchni z [SQL](docs/database/raporty.sql).
- [ ] **Wygląd i obsługa** — obejrzyj logo, ikonę, ekran startowy, grafiki diet, ręczne przejście między miesiącami, pozostałe formularze, widoki klienta i administratora oraz błędy integracji. Sprawdź oba motywy, powiększony tekst, mały ekran, przewijanie, klawiaturę i dostępność przycisków. Zapisz wyniki i zrzuty bez danych wrażliwych.
- [ ] **Regresja** — porównaj rzeczywiste odpowiedzi API z kontraktem, uruchom testy na PostgreSQL 17 z Mailpit, testy JVM i emulatora, Ruff, Lint, build debug i release. Uzupełnij wykaz przypadków w [docs/testy.md](docs/testy.md) oraz stan w tabeli odbioru.

## 3. Odbiór wymagający konfiguracji właściciela

| Potrzebny dostęp | Kiedy uznać zadanie za wykonane |
|---|---|
| Własny Nominatim z danymi Polski i `GEOCODER_SEARCH_URL` | Zapisz nowy adres w zasięgu, wykaż odmowę poza 50 km i obsłuż niedostępność dostawcy. Poprzedni odbiór używał kontrolowanej odpowiedzi. |
| Publiczne HTTPS, SMTP i testowa skrzynka właściciela | Sprawdź dostarczenie poczty, weryfikację, reset hasła, zmianę e-maila i przedłużenie przez kliknięcie linku. Ustaw `PUBLIC_BASE_URL`, `dietaApiOrigin` i `ANDROID_APP_CERT_SHA256` zgodnie z zainstalowanym APK. Sprawdź `/.well-known/assetlinks.json`, otwarcie przy zamkniętej aplikacji i stronę pośrednią. |
| Konto sprzedawcy Przelewy24 Sandbox i publiczny adres API | Wykonaj zakup i dopłatę w sandboxie. Potwierdź odbiór `POST /api/v1/payments/przelewy24/callback`, weryfikację po stronie serwera, powrót do aplikacji i stan w bazie. Sprawdź zgodność kwot i pojedyncze rozliczenie. Symulacja operatora i import DEMO nie potwierdzają integracji. |
| GitHub i Render po autoryzacji publikacji i akceptacji kosztów | Według [instrukcji wdrożenia](docs/deployment/render.md) uruchom CI backendu, skonfiguruj chronioną gałąź i środowisko `demo`. Sprawdź migracje PostgreSQL, API i worker z tego samego commita, odpowiedź `/health/ready` oraz działanie zdalnego klienta Android. Zapisz SHA i wynik workflow. |

## 4. Zamknięcie projektu

- [ ] Przejdź cały [scenariusz prezentacji](docs/prezentacja.md) na świeżych danych. Porównaj kwoty, punkty, historię i raport kuchni dla tego samego zamówienia. Jeśli brakuje usług, przećwicz wariant lokalny i wyszczególnij pominięte operacje.
- [ ] Zaktualizuj README, plan, status i wszystkie 98 pozycji odbioru. Przy każdym otwartym punkcie wpisz, co pozostało i jak to potwierdzić. Przygotuj raport końcowy z rozdz. 46 obejmujący funkcje, strukturę, instrukcje uruchomienia i konfiguracji, dowody testów, ograniczenia i wymagane dostępy. Nie wpisuj wartości sekretów.
