# Testy i stan pokrycia

## Regresja z weryfikacją adresów GUS

| Zestaw | Wynik |
|---|---|
| Backend | 59 zaliczonych, 83,88% pokrycia. 102 pary operacja i status HTTP bez rozbieżności z OpenAPI. [JUnit](../reports/backend-final.xml) · [Pokrycie](../reports/coverage-final.xml) |
| Android | 17 testów JVM. Na emulatorze zaliczono zestaw podstawowy, zmiany grupowe z eksportem CSV, przedłużenie, płatność testową z kontrolowanym geokoderem, cztery linki Mailpit i przebiegi obu motywów przy tekście 150%. |
| Dane GUS | Zapytania z kontenera potwierdziły adresy publiczne i odrzucenie niezgodnego kodu pocztowego. Na emulatorze potwierdzono zapis adresu w zasięgu, odmowę poza 50 km, obsługę nieistniejącego budynku, wybór adresu domyślnego oraz ręczny wybór dnia z następnego miesiąca. [Raport emulatora](../reports/regresja-gus-final/index.html) |

## Odbiór na nowym stanowisku z 15 grudnia 2026 r.

Tryb `DIETA_DEMO_PAYMENT=1` skryptu `mobile/acceptance/run_local.py` uruchamia zakup z lokalnym symulatorem. Test otwiera stronę płatności w osobnym oknie Androida, potwierdza ją i sprawdza aktualny stan zamówienia po powrocie. Skrypt sprawdza w osobnej bazie, czy zapis miał dostawcę `DEMO`, status `VERIFIED` i oczekiwaną kwotę testową.

Tryb `DIETA_ADDRESSES=1` tego samego skryptu uruchamia lokalny serwer HTTP z odpowiedziami w formacie Nominatim. Na emulatorze sprawdza zapis fikcyjnego adresu w Warszawie, blokadę zapisu poza zasięgiem i komunikat po błędzie dostawcy. Na końcu porównuje zawartość książki adresowej w tymczasowej bazie PostgreSQL. Do uruchomienia użyj emulatora i zwolnij port 8000, zgodnie z instrukcją odbioru niżej.

Tryb `DIETA_ADDRESSES=GUS` sprawdza na emulatorze rzeczywiste adresy instytucji publicznych w Warszawie i Suwałkach, błędny numer budynku oraz stan książki adresowej w osobnej bazie PostgreSQL. Podczas zakupu scenariusz przechodzi do następnego miesiąca, wybiera dzień ręcznie i sprawdza, czy zaznaczenie przetrwa przełączenie miesięcy. Test wysyła wyłącznie przykładowe dane adresowe budynków publicznych.

Tryb `DIETA_MAIL_LINKS=1` uruchamia osobny test stron otwieranych z wiadomości Mailpit. Skrypt pobiera pełne linki z jednorazowej skrzynki. WebView emulatora otwiera je przez adres hosta emulatora `10.0.2.2`, zachowując ścieżkę i fragment linku. Test obejmuje aktywację konta, reset hasła i odmowę ponownego użycia obu linków oraz wyświetlenie kodów zmiany e-maila i przedłużenia. API sprawdza logowanie starym i nowym hasłem. Automatyczne przekazanie publicznego linku HTTPS do aplikacji wymaga odbioru Android App Links na docelowej domenie.

Test `LocalIdleConnectionAcceptanceTest` używa działającego API Compose. Uruchom go na emulatorze z katalogu `mobile` poleceniem `.\gradlew.bat :app:connectedDebugAndroidTest "-Pandroid.testInstrumentationRunnerArguments.class=pl.dietaudzika.app.LocalIdleConnectionAcceptanceTest" "-Pandroid.testInstrumentationRunnerArguments.idleConnection=1"`. Sprawdza trzy kolejne zapytania do katalogu z ośmiosekundową przerwą między wywołaniami.

| Zestaw | Wynik |
|---|---|
| Pytest na osobnym PostgreSQL 17 i Mailpit | 55 zaliczonych, pokrycie 83,53% (3200 z 3831 wierszy). Audyt zestawił 98 par operacja i status HTTP z OpenAPI, bez rozbieżności odpowiedzi JSON. [JUnit](../reports/backend.xml) · [Coverage XML](../reports/coverage.xml) |
| Android JVM | 17 zaliczonych, w tym 6 dla finalnego klienta i 11 dla trybu demo. Sprawdzono transport i błędy HTTP, przekroczenie czasu oczekiwania, ponowienie odczytu po utracie sieci, izolację sesji, potwierdzenie grupowe i zapis CSV w UTF-8. [JUnit](../mobile/app/build/reports/tests/testDebugUnitTest/index.html) |
| Android 17, zestaw podstawowy | 6 zaliczonych na emulatorze z jednorazową bazą i API. [Raport emulatora](../reports/android-regression/index.html) |
| Scenariusz zmian grupowych na Androidzie 17 | Logowanie, wycena grupy, oczekująca dopłata przy ponownym wejściu i odtworzeniu aktywności, anulowanie dwóch dostaw, zakup za 49,00 pkt i panel administratora. Wynik finansowy i stan dostaw sprawdzono w osobnym PostgreSQL. [Raport emulatora](../reports/android-group-default/index.html) |
| Motywy i zapis CSV | Zmiany grupowe sprawdzono w obu motywach przy tekście 150%. W pełnym przebiegu nocnym odczytano również ponowną wycenę i operacje portfela. W osobnym przebiegu systemowy selektor Androida zapisał CSV w katalogu Pobrane, a test odczytał nagłówek i pozycje z zapisanego pliku. [Motywy](ui/interfejs.md#zmiany-grupowe-przy-tekście-150) · [Raport nocny](../reports/android-group-night/index.html) · [Raport zapisu CSV](../reports/android-export/index.html) |
| Wąski ekran 320 dp, tekst 150% | Po zmianie układu filtrów portfela zaliczono scenariusz grupowy oraz otwarcie historii i wygasających partii. [Raport 320 dp](../reports/android-group-320dp/index.html) · [Zrzut portfela](ui/historia-punktow-320dp.png) |
| Kompilacja i kontrola statyczna | APK debug i niepodpisany release, Ruff, kompilacja Pythona i Android Lint z 0 błędów oraz 31 ostrzeżeniami. [Android Lint](../mobile/app/build/reports/lint-results-debug.html) |

Dodane testy backendu potwierdzają rotację tokenu i unieważnienie pojedynczego urządzenia, filtry i uprawnienia administratora, zwrot do źródłowych partii punktów dla dwóch dostaw, odporność na równoległe anulowania, odrzucenie błędnego podpisu P24, rozliczenie grupowej dopłaty z symulowanym operatorem oraz wznowienie zadania workera po wygaśnięciu dzierżawy. Sprawdzenie odpowiedzi API obejmuje zaobserwowane statusy i schematy JSON, również błędy. [Polecenie audytu](api/kontrakt.md#sprawdzenie-kontraktu)

Scenariusz urządzeniowy zmian zamówień uruchamia się przez `mobile/acceptance/run_local.py` z opcją `DIETA_GROUP_CHANGES=1`. Opcja `DIETA_EXPORT_CSV=1` uruchamia zapis w systemowej aplikacji Dokumenty z otwartym lokalnym katalogiem Pobrane. Zestaw używa własnej bazy i wymaga wolnego portu 8000, tak samo jak zestaw podstawowy.

## Odbiór Androida z 13 grudnia 2026 r.

Rozszerzony scenariusz urządzeniowy przeszedł z lokalnym FastAPI i PostgreSQL na ekranie 320 × 568 dp w obu motywach przy czcionce 150%. Obejmuje korektę danych konta oraz zamówienie po przekroczeniu zakresu dni i limitu punktów. Każdy przebieg zakończyła kontrola zapisanego zamówienia w bazie. [Zrzuty i obserwacje](ui/interfejs.md#formularze-na-telefonie-o-szerokości-320-dp)

W dwóch kolejnych przebiegach klient zmienił kaloryczność dostawy i wykorzystał ofertę z Mailpit. Sprawdzono w Androidzie i PostgreSQL saldo po zwrocie i zakupie z rabatem. [Wynik rozliczenia](ui/interfejs.md#zmiana-dostawy-i-przedłużenie)

## Odbiór lokalny z 11–12 grudnia 2026 r.

**68 testów zaliczonych, 0 błędów i 0 pominiętych.** Backend 49/49, Android JVM 13/13, emulator 6/6. Pokrycie backendu wyniosło 76,38% (2926/3831 wierszy). Wyniki odnoszą się do kopii roboczej. Backend działał na Pythonie 3.12 i PostgreSQL 17, a klient na emulatorze Medium Phone z Androidem 17. Bazy i konta odbiorowe były jednorazowe. [Wyniki uruchomień](../IMPLEMENTATION_STATUS.md) · [Zakres każdego z 98 kryteriów](kryteria-akceptacji.md)

| Obszar | Dowód |
|---|---|
| Backend | [JUnit Pytest](../reports/backend-testcontainers.xml), [pokrycie linii Pythona](../reports/coverage-final.xml) |
| Android JVM | [Raport JUnit](../mobile/app/build/reports/tests/testDebugUnitTest/index.html) obejmuje reguły demo, HTTP przez MockWebServer i odczyt historii finalnego klienta przez repozytorium z MockK. |
| Android na emulatorze | [Raport urządzeniowy](../mobile/app/build/reports/androidTests/connected/debug/index.html) i [przebieg odbioru z lokalnym serwerem](../reports/android-acceptance-final.txt) |
| Kontrole techniczne | [Android Lint](../mobile/app/build/reports/lint-results-debug.html), [kompilacja i JUnit](../reports/android-jvm-final.txt), [budowa obrazu](../reports/docker-build.txt), [worker](../reports/worker.txt) |

Raport pokrycia mierzy wiersze Pythona wykonane przez Pytest. Kod Kotlin, instrukcje SQL i działania zewnętrznego operatora mają osobne sprawdzenia.

## Inwentarz backendu

Każdy wiersz podaje cel przez nazwę operacji, wejście i oczekiwany efekt. Nazwy odpowiadają funkcjom w [backend/tests](../backend/tests). Poniższy inwentarz opisuje pierwotny zestaw. Dodatkowe przypadki obejmują [odbiór funkcjonalny](../backend/tests/test_acceptance.py) i [powiadomienia płatnicze oraz FEFO](../backend/tests/test_checkout.py).

| Funkcja | Dane i oczekiwany wynik |
|---|---|
| test_catalog_pages_and_details | Strona po 3, wyszukiwanie diety wegańskiej i błędne ID → 8 diet bez duplikatów, szczegóły i obsłużone błędy. |
| test_all_variants_and_menu_cycle | 56 wariantów i daty oddalone o 28 dni → zgodne porcje, alergeny, cena i energia ±2%. |
| test_estimate_and_session | Leśna Uczta, 31 dni, różne tokeny → ochrona wyceny i cena według progów. |
| test_promotion_read_only_and_pricing_from_database | Baza 7001 gr, oferta 10% → 8601 gr przed rabatem, remis na korzyść progu, brak rezerwacji. |
| test_fixed_and_bounded_portions | Stała masa i limit gramów → skalowanie respektuje ograniczenia i odrzuca niemożliwy cel. |
| test_lead_time_and_weekends | Wtorek 22.12.2026, weekendy włączone lub wyłączone → sobota albo poniedziałek jako pierwszy dzień. |
| test_closed_range_and_holiday | Domknięty zakres i święto → dokładna liczba dni, błąd 422 dla niedoboru i nadmiaru. |
| test_manual_selection | Ręczne listy dat → akceptacja poprawnej listy, odmowa duplikatów i niedozwolonych terminów. |
| test_cursor_scope_and_midnight | Zmiana parametrów lub doby → stary kursor traci ważność. |
| test_horizon_and_limits | Krótkie okno i obniżony limit → brak wyjścia poza skonfigurowane granice. |
| test_calendar_requires_verified_account | Brak sesji lub weryfikacji → odpowiednio 401 albo 403. |
| test_warsaw_midnight_and_leap_day | Chwile przy północy oraz 29 lutego → termin wyznaczony według Warszawy. |
| test_persisted_quote | 31 dat w odwrotnej kolejności → zapis uporządkowany na 15 minut, do zapłaty 223975 gr. |
| test_available_points_and_no_reservations | 7000 jednostek, 5300 zajętych, osobna partia wygasła → wycena 1700 bez nowej blokady. |
| test_rejected_quote_leaves_no_row | Niepoprawny termin, liczba, adres, promocja lub sesja → błąd bez zapisu. |
| test_owned_addresses_and_pagination | Dwa konta, kursor i archiwizacja → wyłącznie własne dostępne adresy. |
| test_applied_promotion_only | Różne długości zakupu z ofertą → identyfikator promocji tylko przy jej zastosowaniu. |
| test_parallel_confirmation_and_replay | Dwa równoczesne potwierdzenia jednego zakupu → jedna operacja i zgodne odpowiedzi. |
| test_competing_orders_reserve_only_once | Dwa zakupy konkurujące o środki → jedna skuteczna rezerwacja. |
| test_full_points_funding_and_promotion | Dwie partie, 5850 jednostek, oferta 10% → ACTIVE, poprawne finansowanie pięciu porcji. |
| test_stale_quotes_leave_no_order | Osobno zmiana adresu, upływ ważności i wycofanie receptury → konflikt bez zamówienia. |
| test_cannot_confirm_other_customer_quote | Cudzy identyfikator wyceny → brak możliwości potwierdzenia. |
| test_purchased_snapshots_survive_catalogue_and_address_edits | Edycje po zakupie → pierwotna porcja i adres pozostają w historii. |
| test_demo_can_be_imported_twice | Dwa importy podstawowe w odstępie dwóch dni → dwoje klientów i trzy zamówienia. |
| test_restore_of_expired_points | Zwrot po terminie partii → przywrócenie i natychmiastowe wygaśnięcie. |
| test_history_and_active_pages | Trzy zakupy DEMO i kursor → właściwa kolejność, komplet stron i aktywny podzbiór. |
| test_date_filters_and_archive | Zakres dat i historyczne zamówienie → właściwe dostawy i zachowane dane. |
| test_access_checks_include_order_and_day | Obcy właściciel, złe powiązanie lub brak sesji → 404 albo 401. |
| test_pending_change_and_cutoff | Oczekująca dopłata i przesunięcie daty → blokada zmian oraz właściwa granica dostępności. |
| test_reference_catalog | Dane referencyjne → liczebności, reguły diet i skład receptur zgodne z katalogiem. |
| test_cycle_overlap | Druga wersja o nakładającym się zakresie → naruszenie ograniczenia bazy. |
| test_admin_bootstrap | Dwukrotne utworzenie administratora → jeden zapis i poprawny skrót Argon2id. |
| test_refund_and_duplicate_confirmations | Równoległy zwrot, ponowienie zapłaty i anulowań → jednokrotne księgowania i poprawne saldo. |

## Android

Pierwsze 11 pozycji to [JUnit](../mobile/app/src/test), pozostałe to [testy urządzeniowe](../mobile/app/src/androidTest). Te przypadki wykonano ponownie razem z testami finalnego klienta. [Testy transportu i historii](../mobile/app/src/test/java/pl/dietaudzika/app/AccountApiTest.kt) · [Odbiór z rzeczywistym API](../mobile/app/src/androidTest/java/pl/dietaudzika/app/LocalApiAcceptanceTest.kt)

| Funkcja | Dane i oczekiwany wynik |
|---|---|
| catalogProvidesAllVariants | Katalog demonstracyjny → wszystkie warianty. |
| discountThresholds | Liczby dni wokół progów → odpowiedni procent. |
| thirtyOneForestDays | Leśna Uczta na 31 dni → 2239,75 zł. |
| tuesdayAllowsSaturday | Wtorek → najwcześniej sobota. |
| automaticDatesSkipWeekendsAcrossYearBoundary | Przełom roku → kolejne terminy bez weekendów. |
| downgradeAndCancellationReturnOnlyOriginalPayment | Obniżka i anulowanie → łącznie najwyżej pierwotna wartość. |
| successiveDowngradesUseCurrentDayValueAndRespectCutoff | Dwie obniżki → druga liczona od nowej wartości, z kontrolą terminu. |
| everyDietHasFiveMatchingPortionsAtTwoThousandKcal | 2000 kcal → pięć dopasowanych porcji w każdej diecie. |
| enforcesThreeFullDaysAndMembership | Bliska lub obca data → odmowa zmiany. |
| refundIsNetOfDiscountAndIssuedOnce | Powtórzone anulowanie → jeden zwrot po rabacie. |
| refundExpiresOnAnniversaryAndHistoryRemains | Rocznica → brak dostępnych punktów, historia pozostaje. |
| catalogCanBeFilteredAndReturnsFromDetails | Filtr i wejście w szczegóły → powrót do katalogu. |
| configuresThirtyOneWeekdayDeliveriesAndSavesDraft | 31 dni bez weekendów → zapis szkicu. |
| cancellationUpdatesCalendarAndWalletAndSurvivesRecreation | Anulowanie i odtworzenie aktywności → spójny kalendarz i saldo. |
| dietChangesOnOneDayAndCancellationRefundsTheRemainder | Zmiana jednej daty → zwrot pozostałej wartości przy anulowaniu. |
| oldRefundSurvivesUpgradeAndStaleConfirmationDoesNotCancelChangedDiet | Stary zapis oraz nieaktualne potwierdzenie → zachowany zwrot i ochrona zmienionej diety. |

## Scenariusze rozszerzone

Tabela opisuje docelowe scenariusze. Dla P1 sprawdzono granicę zasięgu, geokodowanie z testową odpowiedzią i pamięć podręczną, w tym odmowę zapisu po błędzie dostawcy. P2 obejmuje konflikt i ponowienie zmiany grupowej oraz powiadomienia symulowanego operatora, w tym spóźnioną dopłatę. W P3–P4 sprawdzono kolejność partii, powtórzenie zadań i ważność oferty. W P5–P6 porównano CSV z API, wynik 110 g i 3 sztuk jaj po pominięciu anulowanej dostawy oraz powroty klientów w zadanym okresie. W P7 wykonano procesy konta przez API i Mailpit oraz logowanie obu ról na emulatorze. W P8 potwierdzono ponowny import. Odbiór u operatora i na zdalnym wdrożeniu pozostaje otwarty.

| Nr | Wejście i kryterium odbioru |
|---|---|
| P1 | Punkty w odległości 0, 20 i powyżej 20 km oraz błąd geokodera → zgoda, zgoda, odmowa, brak fałszywej weryfikacji. |
| P2 | Zmiana grupowa, konflikt wersji, podwójny callback i spóźniona dopłata → atomowość, pojedynczy zwrot, REVIEW po terminie. |
| P3 | Partie z identycznym terminem, rezerwacja i dwa przebiegi workera → stabilny wybór FEFO, brak podwójnego wygaśnięcia. |
| P4 | Ostatnia dostawa za 3 dni, ponowienie wysyłki, kod po 168 godzinach → jedna oferta, wygasły kod odrzucony. |
| P5 | Dwie porcje po 55 g jaja i jedna anulowana dostawa → 110 g, 3 sztuki, zgodność CSV z API i SQL. |
| P6 | Jeden zakup przed okresem i dwa w nim → dwa powtórzenia jednego klienta, nowa wycena po ponowieniu. |
| P7 | Android, Mailpit, dwa konta i administrator → aktywacja, logowanie, odzyskanie hasła i odmowa dostępu poza rolą. |
| P8 | Powtórny import prezentacyjny, przebieg płatności sandbox, SMTP i wdrożenie demo → brak duplikatów, zgodność z [prezentacją](prezentacja.md). |

## Powtórzenie i raport

Polecenia PowerShell wykonuje się w katalogu projektu. Wymagane są Docker Desktop, środowisko Python z zależnościami projektu i coverage. Testcontainers tworzy osobny PostgreSQL i Mailpit. Alternatywny przebieg na istniejącym lokalnym PostgreSQL opisuje [instrukcja bazy](database/uruchomienie.md). Testy poczty korzystają z lokalnych portów SMTP i HTTP przekazanych w środowisku.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
New-Item -ItemType Directory -Force reports | Out-Null
.\.venv\Scripts\python.exe -m coverage run --source=backend '--omit=backend/tests/*' -m pytest -q backend/tests --postgres-container --junitxml=reports/backend-testcontainers.xml
.\.venv\Scripts\python.exe -m coverage xml -o reports/coverage-final.xml
```

Dla Androida ustaw JDK Android Studio i wybierz uruchomiony emulator testowy przez `ANDROID_SERIAL`. Na nowym stanowisku użyto `emulator-5554`. [Program odbiorowy](../mobile/acceptance/run_local.py) zajmuje port 8000, uruchamia FastAPI i bazę pokazową, przekazuje jednorazowe hasło do testów i po zakupie sprawdza zamówienie w PostgreSQL. Emulator łączy się z serwerem debug przez `10.0.2.2`.

```powershell
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
& "$env:ANDROID_HOME\platform-tools\adb.exe" devices
$env:ANDROID_SERIAL = 'emulator-5554'
Push-Location mobile
.\gradlew.bat :app:testDebugUnitTest :app:lintDebug :app:assembleRelease
Pop-Location
docker compose stop api
try {
    .\.venv\Scripts\python.exe mobile/acceptance/run_local.py
} finally {
    docker compose start api
}
```

### Odbiór wizualny Androida

Na osobnym emulatorze testowym ustaw skalę tekstu 150%. Zmienna `DIETA_VISUAL_THEME` włącza zapis zrzutów podczas scenariusza klienta i administratora. Każde uruchomienie tworzy osobną bazę PostgreSQL. Polecenia zakładają ustawione wcześniej `JAVA_HOME` i `ANDROID_SERIAL`.

Aby powtórzyć wariant telefonu o szerokości 320 dp, przed ustawieniem skali tekstu wykonaj na tym emulatorze `adb -s $env:ANDROID_SERIAL shell wm size 640x1136` oraz `adb -s $env:ANDROID_SERIAL shell wm density 320`. Scenariusz sprawdza poprawienie błędnego adresu e-mail i powtórzonego hasła, ponowienie logowania po odmowie serwera oraz korektę liczby dni i punktów przed zakupem.

Wariant ze zmianą dostawy i przedłużeniem uruchom, ustawiając `$env:DIETA_RENEWAL = '1'` przed pętlą. Skrypt tworzy jednorazową skrzynkę Mailpit i przekazuje kod z wiadomości do formularza Androida. W wariancie grupowym ustaw `$env:DIETA_GROUP_CHANGES = '1'`. Te dwa warianty uruchamiaj na osobnych bazach.

```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
$fontScale = (& $adb -s $env:ANDROID_SERIAL shell settings get system font_scale).Trim()
docker compose stop api
& $adb -s $env:ANDROID_SERIAL shell settings put system font_scale 1.5
try {
    foreach ($theme in 'Dzienny', 'Nocny') {
        $env:DIETA_VISUAL_THEME = $theme
        .\.venv\Scripts\python.exe mobile/acceptance/run_local.py
        if ($LASTEXITCODE -ne 0) { throw "Nieudany przebieg: $theme" }
    }
    & $adb -s $env:ANDROID_SERIAL pull /data/local/tmp/dieta-odbior reports/
} finally {
    Remove-Item Env:DIETA_VISUAL_THEME, Env:DIETA_RENEWAL, Env:DIETA_GROUP_CHANGES -ErrorAction SilentlyContinue
    if ($fontScale -eq 'null') {
        & $adb -s $env:ANDROID_SERIAL shell settings delete system font_scale
    } else {
        & $adb -s $env:ANDROID_SERIAL shell settings put system font_scale $fontScale
    }
    docker compose start api
}
```
