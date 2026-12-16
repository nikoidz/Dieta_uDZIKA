# Dieta Udzika — raport odbioru

System składa się z natywnej aplikacji Android, FastAPI, bazy PostgreSQL i osobnego workera. Ceny, daty dostaw, dostępność adresów, rozliczenia i uprawnienia wyznacza backend. Lokalny odbiór obejmuje klienta połączonego z FastAPI i PostgreSQL oraz odbiór poczty w Mailpit. Pełny pokaz na zdalnym środowisku wymaga konfiguracji opisanej poniżej.

## Funkcje

| Obszar | Zakres |
|---|---|
| Konta | Rejestracja i weryfikacja adresu e-mail, logowanie i odnawianie sesji, wylogowanie urządzenia, reset i zmiana hasła, zmiana e-maila, anonimizacja konta i role klienta oraz administratora. |
| Katalog i zakup | Osiem diet, 56 wariantów, 200 receptur z wartościami odżywczymi i alergenami, cykl 28 dni, kalendarz ręczny i automatyczny, weryfikacja zasięgu 50 km, wycena i rabaty. |
| Dostawy | Szczegóły wielu zamówień, zakup z historii, zmiana diety, kalorii, porcji, terminu lub adresu. Wspólna wycena i atomowe zatwierdzenie grupy zmian, anulowania, zwroty, dopłaty i historia. |
| Płatności, punkty i poczta | Lokalna symulacja płatności, integracja Przelewy24 Sandbox, częściowe i pełne finansowanie punktami, FEFO, rozdział zwrotu według źródeł, historia i terminy ważności, przypomnienia oraz oferta przedłużenia. |
| Administrator i kuchnia | Listy, filtry, szczegóły klientów i ich zakupów, statystyki, płatności, dostawy, zapotrzebowanie na składniki, zestawienie porcji i eksport CSV. |
| Android | Polski interfejs Kotlin/Compose, autorski znak dzika, grafiki diet, motywy dzienny, nocny i systemowy z zapisem wyboru oraz odrębna nawigacja administratora. |

[Kryteria rozdziału 44 z dowodami i warunkami odbioru](kryteria-akceptacji.md)

## Źródła i uruchomienie

| Element | Pliki i instrukcje |
|---|---|
| Android | `mobile/app/`, katalog wersji i Gradle Wrapper w `mobile/gradle/`. Otwórz `mobile/` w Android Studio z JDK 25, SDK 37 i Build Tools 36.0.0. Zbuduj `:app:assembleDebug` i wybierz emulator. [Instrukcja Androida](../README.md#uruchomienie-androida) |
| Backend i PostgreSQL | `backend/`, `backend/migrations/`, `backend/data/`, `compose.yaml`. Z katalogu głównego utwórz plik `.env` według instrukcji pierwszego startu i wykonaj `docker compose up -d --build --wait`. Usługa `init` migruje bazę i importuje katalog. [Pierwszy start](../START_TUTAJ.md) · [ERD i migracje](database/slownik.md) |
| Uruchomienie pokazu | Na świeżej bazie załaduj dane poleceniem `docker compose exec api python demo.py --presentation`. Ustaw hasło konta pokazowego przez Mailpit. Administratora utwórz poleceniem `docker compose exec api python bootstrap_admin.py`. Płatność testową można wykonać lokalnie bez konta operatora i bez opłat. [Scenariusz dla prowadzącego](prezentacja.md) |
| API i reguły | `docs/api/openapi.json`, `docs/database/raporty.sql`, opisy modeli i diagramy. [Swagger UI lokalnego API](http://127.0.0.1:8000/docs) · [Algorytmy i przypadki brzegowe](algorytmy.md) · [Diagramy](architektura.md) |
| Testy i CI/CD | `backend/tests/`, `mobile/app/src/test/`, `mobile/app/src/androidTest/`, `mobile/acceptance/run_local.py`. Pipeline backendu znajduje się w `.github/workflows/backend-ci-cd.yml`. [Powtórzenie odbioru](testy.md) · [Konfiguracja GitHub Actions](deployment/render.md#github-actions-dla-backendu) |

## Wyniki stanowiska odbiorowego

Na Windows uruchomiono PostgreSQL 17.12 z rewizją `0011_kitchen_units`, katalogiem ośmiu diet i 200 posiłków. Proces inicjalizacji zakończył się kodem 0. FastAPI zwróciło `{"status":"ready"}`. Worker dostarczył wiadomość resetowania do lokalnego Mailpit. Po zmianie hasła API zwróciło trzy zamówienia i saldo dla zweryfikowanego konta pokazowego. W raporcie kuchni porównano 23 składniki z tymi samymi danymi w SQL i CSV. Zestawienie całej bazy pokazało sześć opłaconych zamówień i cztery ponowione zakupy.

Na emulatorze Androida 17 uruchomiono APK debug. Scenariusz z osobną bazą sprawdził logowanie, historię i portfel, wycenę i potwierdzenie grupy, wznowienie oczekującej dopłaty po ponownym wejściu i odtworzeniu aktywności, anulowanie dwóch innych dni, zakup za punkty i odczyt raportu kuchni przez administratora. W PostgreSQL potwierdzono dwa atomowo anulowane dni, dwie dostawy oczekujące na dopłatę i nowe zamówienie ACTIVE za 49,00 pkt. [Raport testów](testy.md)

Zaliczono 55 testów backendu na rzeczywistym PostgreSQL 17 i Mailpit, 17 testów JVM i 6 testów podstawowego zestawu urządzeniowego. Odbiór zmian grupowych powtórzono w obu motywach przy tekście 150%. W motywie nocnym sprawdzono również ponowny zakup z aktualną wyceną oraz historię i daty ważności punktów. Pokrycie backendu wyniosło 83,53%. Audyt porównał 98 par operacja i status HTTP z kontraktem, bez rozbieżności w otrzymanych odpowiedziach JSON. Zbudowano APK debug i niepodpisany APK release. Android Lint podał 0 błędów i 31 ostrzeżeń. [Polecenia i dowody](testy.md) · [Zrzuty z emulatora](ui/interfejs.md#zmiany-grupowe-przy-tekście-150)

Systemowy selektor plików na emulatorze zapisał raport kuchni w katalogu Pobrane. Test odczytał z dokumentu nagłówek i pozycje. Po zmianie układu filtrów portfela powtórzono scenariusz przy szerokości 320 dp i czcionce 150%. Sprawdzono kontrast głównego tekstu i przycisku w obu motywach. Pełny przegląd widoków i czytnika ekranu pozostaje poza wykonanym odbiorem. [Zakres sprawdzenia interfejsu](ui/interfejs.md)

Po dodaniu lokalnego symulatora zaliczono 57 testów backendu. Na emulatorze Androida 17 potwierdzono płatność testową 49,00 zł i powrót do aktywnego zamówienia. W PostgreSQL sprawdzono jeden wpis płatności `DEMO` ze stanem `VERIFIED`. [Scenariusz pokazu](prezentacja.md#lokalna-symulacja-płatności)

Na emulatorze sprawdzono też książkę adresową z lokalnym serwerem HTTP zgodnym z formatem odpowiedzi Nominatim. Test potwierdził zapis fikcyjnego adresu, odmowę poza 50 km i komunikat o chwilowej niedostępności dostawcy. PostgreSQL zawierał wyłącznie zaakceptowany nowy adres. [Instrukcja testu](testy.md)

W WebView emulatora otwarto cztery linki odebrane w lokalnym Mailpit. Aktywacja konta i reset hasła przeszły wraz z odmową ponownego użycia linków. Strony zmiany e-maila i przedłużenia diety pokazały kody. Weryfikacja publicznej domeny i automatycznego otwierania aplikacji pozostaje częścią odbioru Android App Links. [Instrukcja testu](testy.md)

Końcowy audyt objął 59 testów backendu z PostgreSQL i Mailpit, 102 pary operacja i status HTTP bez rozbieżności z OpenAPI oraz 17 testów JVM. Z kontenera sprawdzono rzeczywiste dane GUS dla adresów instytucji w Warszawie i Suwałkach, w tym odrzucenie niezgodnego kodu pocztowego. [Testy](testy.md) · [Źródło danych adresowych GUS](https://geo.stat.gov.pl/api/fts/)

## Odbiór zewnętrzny

Obecny pokaz działa na lokalnym FastAPI i PostgreSQL. APK debug w emulatorze kieruje zapytania na `10.0.2.2:8000`. Z lokalnego backendu można już weryfikować adresy przez publiczne API GUS. Udostępnienie aplikacji poza komputerem wymaga hosta HTTPS, bazy i workera oraz instalowalnego APK z adresem tego hosta i podpisem. Konfiguracja wdrożenia znajduje się w projekcie. [Uruchomienie zdalne](deployment/render.md)

| Zależność | Konfiguracja właściciela i dowód wykonania |
|---|---|
| GitHub i Render | Wskaż repozytorium i udziel zgody na publikację. Po akceptacji kosztów połącz Blueprint z repozytorium, ustaw środowisko `demo` oraz sekret i identyfikatory usług w GitHub Actions. Zapisz SHA zakończonego CI/CD, stan workera i wynik publicznego `/health/ready`. [Wdrożenie i wycofanie](deployment/render.md) |
| Przelewy24 Sandbox | Wprowadź dane konta sandbox do środowiska API. Wykonaj zakup i dopłatę, sprawdź dostarczenie callbacku na HTTPS, powrót do aplikacji oraz pojedynczy zapis rozliczenia w PostgreSQL. Lokalnie operator był symulowany w testach. [Konfiguracja operatora](api/uruchomienie.md#przelewy24-sandbox) |
| SMTP i Android App Links | Skonfiguruj SMTP, publiczny URL i odcisk certyfikatu APK. W testowej skrzynce właściciela sprawdź linki do weryfikacji, resetu, zmiany e-maila i przedłużenia, także przy zamkniętej aplikacji. Lokalną pocztę odebrał Mailpit. [Zmienne usług i App Links](deployment/render.md#konfiguracja-integracji) |
| Geokoder | Po wdrożeniu włącz opcję GUS albo skonfiguruj własny Nominatim z danymi Polski. W publicznej konfiguracji powtórz sprawdzenie adresu i odmowę poza zasięgiem. [Adresy i zasięg](api/uruchomienie.md#adresy-i-zasięg-dostaw) |
