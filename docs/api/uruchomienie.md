# FastAPI na lokalnym komputerze

API obejmuje katalog, jadłospis, terminy i adresy, wycenę i potwierdzenie zamówienia z punktami oraz historię dostaw. Serwer obsługuje także zmiany jednej lub wielu dostaw, portfel, płatności sandbox i raporty administratora. [Swagger UI](http://127.0.0.1:8000/docs)

## Uruchomienie w Docker Compose

Polecenia wykonaj z katalogu projektu. Na nowym stanowisku z Docker Desktop i Pythonem 3.12 utwórz lokalny plik konfiguracji z losowymi sekretami. Jeśli projekt już ma plik `.env`, zachowaj dotychczasowe wartości `POSTGRES_PASSWORD` i `ACCESS_TOKEN_SECRET`. Brakujący klucz podpisu możesz dodać poleceniem z sekcji o uruchomieniu na komputerze.

```powershell
if (-not (Test-Path .env)) {
    @'
from pathlib import Path
import secrets

config = Path(".env.example").read_text(encoding="utf-8")
config = config.replace("POSTGRES_PASSWORD=", "POSTGRES_PASSWORD=" + secrets.token_hex(32), 1)
config = config.replace("ACCESS_TOKEN_SECRET=", "ACCESS_TOKEN_SECRET=" + secrets.token_urlsafe(48), 1)
with open(".env", "x", encoding="utf-8") as file:
    file.write(config)
'@ | py -3.12 -
}
docker compose up -d --build
docker compose ps -a
```

Po zgłoszeniu gotowości PostgreSQL usługa `init` uruchamia migracje do najnowszej rewizji i importuje katalog. Obie operacje wykonuje w jednej transakcji z blokadą w bazie. Kod zakończenia 0 dla `init` pozwala uruchomić API i worker. Stan API sprawdzisz przez [punkt gotowości](http://127.0.0.1:8000/health/ready), a wiadomości otworzysz w [skrzynce Mailpit](http://127.0.0.1:8025). Baza oraz skrzynka zachowują dane w nazwanych woluminach. [Mechanizm gotowości Mailpit](https://mailpit.axllent.org/docs/integration/healthcheck/)

Do diagnostyki użyj `docker compose logs init api worker`. Stan workera zależy od czasu ostatniego poprawnie zakończonego przebiegu. Polecenie `docker compose stop` zatrzymuje lokalny zestaw, a `docker compose up -d` pozwala wznowić pracę. Po zmianie kodu ponownie dodaj `--build`.

API, worker i inicjalizacja korzystają z lokalnej usługi `db` na porcie 5432. DBeaver łączy się przez port hosta `POSTGRES_PORT` (domyślnie 55432). Emulator Androida korzysta z `http://10.0.2.2:8000`. Linki w Mailpit otwierane na komputerze używają `PUBLIC_BASE_URL`. Poczta w lokalnym Compose trafia do Mailpit. Dane konta Przelewy24 Sandbox można dodać później w `.env`.

## Uruchomienie na komputerze

Polecenia PowerShell wykonuj z katalogu głównego projektu. Potrzebne są działający PostgreSQL, migracje i zaimportowany katalog. [Przygotowanie bazy](../database/uruchomienie.md)

```powershell
docker compose up -d --wait db
uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt
.\.venv\Scripts\python -c "from dotenv import dotenv_values,set_key; import secrets; p='.env'; _=dotenv_values(p).get('ACCESS_TOKEN_SECRET') or set_key(p,'ACCESS_TOKEN_SECRET',secrets.token_urlsafe(48))"
.\.venv\Scripts\python -m uvicorn api:app --app-dir backend --host 127.0.0.1 --port 8000
```

Polecenie konfiguracyjne jednorazowo zapisuje losowy klucz podpisu w lokalnym pliku `.env`. Po starcie [stan gotowości](http://127.0.0.1:8000/health/ready) potwierdza dostęp do katalogu i polityki cenowej w bazie.

## Sprawdzenie 31 dni Leśnej Uczty

W drugim oknie PowerShell wykonaj poniższe polecenia. Używają konta fikcyjnego klienta utworzonego przez `backend/demo.py`. Skrypt konsolowy wydaje temu klientowi podpisany token na 15 minut. HTTP sprawdza podpis, termin, rodzaj tokenu oraz stan konta. Wycena jest odczytem. Nie tworzy zamówienia i nie rezerwuje promocji.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$diet = (Invoke-RestMethod "$base/diets?q=forest").items[0]
$variant = (Invoke-RestMethod "$base/diets/$($diet.id)/variants") | Where-Object kcal -eq 2000
$token = .\.venv\Scripts\python backend/demo_access.py
$body = @{variant_id=$variant.id; day_count=31} | ConvertTo-Json
Invoke-RestMethod "$base/orders/estimate" -Method Post -ContentType 'application/json' -Headers @{Authorization="Bearer $token"} -Body $body | ConvertTo-Json -Depth 3
```

Oczekiwane wartości to 8500 gr za dzień, 263500 gr przed rabatem, 39525 gr rabatu i 223975 gr do zapłaty. Dla 30 dni serwer zwraca również próg 31 dni. Przy 31 dniach obowiązuje już najwyższy próg. Gdy ważna promocja daje taki sam rabat jak liczba dni, serwer wskazuje rabat ilościowy.

Jadłospis można sprawdzić bez logowania. Data wybiera wersję menu i dzień cyklu. Kaloryczność określa gramatury. Każdy z pięciu posiłków zawiera listę składników, alergeny i przeliczone wartości odżywcze.

```powershell
Invoke-RestMethod "$base/diets/$($diet.id)/menu?date=2026-11-29&kcal=2000" | ConvertTo-Json -Depth 7
.\.venv\Scripts\python -m pytest -q backend/tests
```

## Adresy i zasięg dostaw

Na pokazie bez Nominatim ustaw w lokalnym `.env` opcję `LOCAL_DEMO_GEOCODER=1` i wykonaj `docker compose up -d --build --wait`. Tryb wymaga lokalnego adresu API oraz Mailpit. Użyj fikcyjnego adresu **Kuby 1** albo **Przykładowa 1**, **00-001 Warszawa**. Fikcyjna **Testowa 2, 16-400 Suwałki** pozwala pokazać odmowę dostawy. Ustawienie `GEOCODER_SEARCH_URL` ma pierwszeństwo i pozwala użyć właściwego dostawcy.

Do sprawdzania rzeczywistych adresów ustaw `GEOCODER_GUS_ENABLED=1` przy pustym `GEOCODER_SEARCH_URL`. Gdy działa też lokalny tryb demonstracyjny, zapisane fikcyjne adresy nadal są obsługiwane bez połączenia z GUS. Pozostałe zapytania trafiają do usługi GUS, która jest dostępna bezpłatnie pod warunkiem podania źródła. Backend przesyła miejscowość, kod pocztowy, ulicę i numer budynku. Sprawdza zgodność tych czterech danych z odpowiedzią i oblicza odległość od najbliższego regionu. Wynik może zależeć od aktualności rejestru adresowego. [Źródło danych adresowych GUS](https://geo.stat.gov.pl/api/fts/)

Zastosuj migracje do wersji `0008_geocoding_precision` lub nowszej i zaimportuj katalog z 18 miastami. W lokalnym pliku `.env` ustaw `GEOCODER_SEARCH_URL` na pełny adres zasobu `/search` własnej instancji Nominatim z danymi Polski. Adres `http://127.0.0.1:8081/search` dotyczy geokodera i API działających bezpośrednio na tym samym komputerze. Dla API w kontenerze użyj prywatnego adresu HTTPS dostępnego z kontenera lub usługi o nazwie `nominatim` we wspólnej sieci Docker. Geokoder wymaga osobnego uruchomienia. Opcjonalnie ustaw `GEOCODER_USER_AGENT`. Po zmianie konfiguracji odtwórz kontener poleceniem `docker compose up -d api` lub uruchom ponownie lokalny proces FastAPI. [Przygotowanie bazy](../database/uruchomienie.md) · [Dokumentacja wyszukiwania Nominatim](https://nominatim.org/release-docs/latest/api/Search/)

W Profilu wybierz **Adresy dostawy**, dodaj adres i sprawdź zasięg. Backend wysyła do geokodera miejscowość, kod pocztowy, ulicę, jeśli jest podana, oraz numer budynku. Numer lokalu i wskazówki dla dostawcy zostają w aplikacji i jej bazie. Publiczna instancja OSMF wyklucza przesyłanie danych osobowych lub poufnych. Backend korzysta ze skonfigurowanej prywatnej instancji i przechowuje znalezione współrzędne w pamięci podręcznej PostgreSQL przez 30 dni. [Zasady publicznej instancji Nominatim](https://operations.osmfoundation.org/policies/nominatim/)

`POST /api/v1/addresses/validate` zwraca najbliższe miasto, odległość w linii prostej i decyzję o dostawie. Granica 50 km włącznie obowiązuje przed zaokrągleniem odległości do wyświetlenia. Niejednoznaczny adres daje odpowiedź 422, brak usługi 503, a chwilowe zajęcie limitu 429. Zapis i edycja ponownie sprawdzają adres. Pierwszy zapisany adres staje się domyślny. Po usunięciu adresu domyślnego tę rolę przejmuje pierwszy z pozostałych według nazwy i identyfikatora. Poprzednie zamówienia zachowują adres zapisany w chwili zakupu.

## Kalendarz dostaw

W drugim oknie PowerShell wykonaj przykład z lokalnym klientem demonstracyjnym. Żądanie wygeneruje pięć kolejnych dostępnych dni od wskazanej daty. Odpowiedź generatora można od razu przesłać do walidacji.

```powershell
$calendar = 'http://127.0.0.1:8000/api/v1/calendar'
$token = .\.venv\Scripts\python backend/demo_access.py
$headers = @{Authorization="Bearer $token"}
$start = Get-Date -Format 'yyyy-MM-dd'
$options = @{start=$start; day_count=5; skip_weekends=$true} | ConvertTo-Json
$selection = Invoke-RestMethod "$calendar/generate-dates" -Method Post -Headers $headers -ContentType 'application/json' -Body $options
$selection.dates
Invoke-RestMethod "$calendar/validate-dates" -Method Post -Headers $headers -ContentType 'application/json' -Body ($selection | ConvertTo-Json)
```

- `GET /calendar/availability` przyjmuje domknięty przedział `from` i `to`. Przy zablokowanych datach zwraca powód. Kolejną stronę pobiera się przez `cursor` z wartością `next_cursor`, przy tym samym przedziale, koncie i ustawieniu weekendów. Po zmianie daty w Warszawie trzeba pobrać pierwszą stronę ponownie.
- `POST /calendar/generate-dates` bez pola `end` wybiera od daty `start` dokładnie tyle dostępnych dni, ile wynosi `day_count`. Po podaniu `end` liczba dostępnych dni w całym przedziale musi się zgadzać. Przy nadmiarze lub niedoborze serwer zwraca HTTP 422 i prosi o zmianę przedziału lub liczby dostaw.
- `POST /calendar/validate-dates` pozwala sprawdzić ręcznie wskazane, niekolejne daty. Dla poprawnego strukturalnie wyboru zwraca `valid`, najwcześniejszy termin wynikający z wyprzedzenia oraz odrzucone daty. Powtórzenie daty narusza kontrakt i daje HTTP 422.

Pierwszym możliwym terminem jest czwarty dzień kalendarzowy po dzisiejszej dacie w Warszawie. Włączenie `skip_weekends` wyklucza soboty i niedziele. Święta w dni robocze pozostają dostępne. Domyślne ustawienia pozwalają zamówić od 1 do 365 dostaw w horyzoncie do 730 dni od dziś włącznie. W pliku `.env` można ustawić `MAX_DELIVERY_DAYS` od 1 do 365 oraz `DELIVERY_HORIZON_DAYS` od 4 wzwyż. Serwer odczytuje te ustawienia przy uruchomieniu.

## Zapis wyceny z punktami

Poniższy przykład korzysta z istniejącego adresu i portfela fikcyjnego klienta. Pobierz token, wybierz adres i daty, a następnie wyślij identyfikator wariantu oraz liczbę jednostek punktowych. Jednostka odpowiada 0,01 pkt.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$token = .\.venv\Scripts\python backend/demo_access.py
$headers = @{Authorization="Bearer $token"}
$address = (Invoke-RestMethod "$base/addresses" -Headers $headers).items[0]
$diet = (Invoke-RestMethod "$base/diets?q=forest").items[0]
$variant = (Invoke-RestMethod "$base/diets/$($diet.id)/variants") | Where-Object kcal -eq 2000
$options = @{start=(Get-Date -Format 'yyyy-MM-dd'); day_count=31; skip_weekends=$true}
$selected = Invoke-RestMethod "$base/calendar/generate-dates" -Method Post -Headers $headers -ContentType 'application/json' -Body ($options | ConvertTo-Json)
$body = @{variant_id=$variant.id; address_id=$address.id; dates=$selected.dates; skip_weekends=$true; requested_point_units=1700}
$quote = Invoke-RestMethod "$base/orders/quote" -Method Post -Headers $headers -ContentType 'application/json' -Body ($body | ConvertTo-Json)
$quote | ConvertTo-Json -Depth 4
```

HTTP 201 zwraca identyfikator wyceny, moment wygaśnięcia i kwotę do zapłaty. Przy cenach początkowych powyższy przykład daje 2635,00 zł przed rabatem, 395,25 zł rabatu i 2222,75 zł do zapłaty po uwzględnieniu 17,00 pkt. Wycena jest ważna 15 minut. Rezerwacja punktów i promocji należy do potwierdzenia zamówienia. Jeśli żądana liczba punktów przekracza dostępne saldo lub cenę po rabacie, serwer zwraca HTTP 422 i klient może poprawić wybór. Opcjonalne pole `next_threshold_days` w zapisanej wycenie podaje liczbę dodatkowych dostaw potrzebnych do następnego progu.

## Potwierdzenie zamówienia

Kontynuuj w tym samym oknie PowerShell. Poniższe polecenie składa zamówienie na podstawie zapisanej wyceny. Zachowaj wygenerowany UUID i treść żądania do ewentualnego ponowienia.

```powershell
$orderHeaders = $headers.Clone()
$orderHeaders['Idempotency-Key'] = [guid]::NewGuid().ToString()
$confirmation = @{quote_id=$quote.id} | ConvertTo-Json
$order = Invoke-RestMethod "$base/orders" -Method Post -Headers $orderHeaders -ContentType 'application/json' -Body $confirmation
$order | ConvertTo-Json -Depth 4
```

Ponowienie ostatniego wywołania HTTP z tym samym kluczem zwraca pierwotną odpowiedź HTTP 201, również po wygaśnięciu wyceny. Potwierdzenie wykorzystanej wyceny nowym kluczem lub użycie poprzedniego klucza z inną wyceną daje HTTP 409.

Przy dodatniej kwocie pieniężnej zamówienie otrzymuje status `PENDING_PAYMENT`. Serwer rezerwuje wybrane punkty, zaczynając od partii o najbliższym terminie wygaśnięcia. Przyjęty czas na zapłatę wynosi 15 minut od potwierdzenia, maksymalnie do początku daty wygaśnięcia pierwszej wykorzystanej partii w Warszawie. Po przekroczeniu terminu kolejne potwierdzenie tego klienta może zwolnić poprzednią rezerwację w tej samej transakcji. Przy pełnym pokryciu ceny punktami zamówienie od razu otrzymuje status `ACTIVE`, a źródła finansowania są przypisane do konkretnych posiłków. Płatności z dopłatą obsługuje integracja sandbox, a worker przekazuje potwierdzenie do SMTP.

## Zakup z punktami w Androidzie

Po wybraniu adresu i terminów naciśnij **Pobierz wycenę dostaw**. Ekran pokazuje dietę, kaloryczność, daty, adres i rabaty. W sekcji **Leśna Skarbonka** wybierz **Bez punktów**, wpisz liczbę punktów z dokładnością do 0,01 pkt albo wybierz **Użyj maksimum**. Maksimum jest ograniczone przez dostępne saldo i limit `max_point_units_by_price` zwrócony przez FastAPI dla tej wyceny. Po zmianie kwoty wybierz **Przelicz wycenę** i sprawdź oszczędności oraz pozostałą kwotę.

Przycisk **Zamawiam za punkty** składa zamówienie w całości rozliczone punktami. Przy dodatniej pozostałej kwocie **Zamawiam z obowiązkiem zapłaty** tworzy zamówienie oczekujące na płatność. Po przyjęciu Android pobiera numer i aktualny status z API. Przycisk **Zapłać w sandboxie** otwiera przeglądarkę. Do otwartej płatności można wrócić z listy zamówień oczekujących na ekranie Start.

Przed wysłaniem potwierdzenia klient zapisuje UUID wyceny na urządzeniu, osobno dla konta i adresu API. UUID trafia zarówno do `quote_id`, jak i nagłówka `Idempotency-Key`. Po utracie połączenia lub zamknięciu aplikacji wybierz na ekranie Start **Otwórz potwierdzenie zamówienia**. Jeśli serwer przyjął już to żądanie, zwróci pierwotne zamówienie. Po odebraniu identyfikatora zamówienia aplikacja odświeża status przez `GET /api/v1/orders/{order_id}`.

## Przelewy24 Sandbox

Zastosuj migrację `0009_p24_redirect` poleceniem `.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head`. W lokalnym pliku `.env` lub magazynie sekretów backendu ustaw poniższe wartości. API wymaga danych konta **Sandbox**. [Dokumentacja REST Przelewy24](https://developers.przelewy24.pl/index.php?pl=)

| Zmienna | Wartość |
|---|---|
| `P24_MERCHANT_ID`, `P24_POS_ID` | Identyfikatory sprzedawcy i punktu sprzedaży w sandboxie |
| `P24_API_KEY`, `P24_CRC_KEY` | Klucz API do Basic Auth i klucz CRC do podpisów SHA-384 |
| `P24_API_URL` | Opcjonalnie `https://sandbox.przelewy24.pl/api/v1`. Backend akceptuje wyłącznie ten adres. |
| `PUBLIC_BASE_URL` | Publiczny adres HTTPS backendu dostępny z sandboxa i telefonu |
| `P24_STATUS_URL` | Domyślnie `PUBLIC_BASE_URL/api/v1/payments/przelewy24/callback` |
| `P24_RETURN_URL` | Domyślnie `PUBLIC_BASE_URL/platnosc/powrot` |

Po zapisaniu konfiguracji uruchom ponownie FastAPI. Dla tej samej domeny ustaw w kompilacji Androida `dietaApiOrigin`, a w backendzie `ANDROID_APP_CERT_SHA256` zgodnie z sekcją o Android App Links. Strona powrotu zawiera link do aplikacji. Zamknięcie przeglądarki również pozwala wrócić do potwierdzenia. Dopóki jest ono widoczne na pierwszym planie, aplikacja sprawdza aktualny status oczekującej płatności co osiem sekund. Worker backendu obsługuje wygasłe rezerwacje i wysyłkę potwierdzeń.

**Obsługa transakcji.** Zalogowany klient wysyła do `POST /api/v1/payments/create` identyfikator swojego zamówienia albo modyfikacji i nagłówek `Idempotency-Key`. Kwota pochodzi z bazy. Serwer rejestruje jedną bieżącą próbę, a Android otwiera zwrócony adres w domenie sandboxa. Zamówienia pokryte w całości punktami nie wymagają tej operacji. Po powrocie z przeglądarki odczyt `GET /api/v1/payments/{payment_id}/status` pokazuje stan rozliczenia. Zamknięcie karty lub nieudana próba w banku może pozostawić stan oczekujący. Użytkownik może wznowić płatność albo anulować bieżącą próbę i rozpocząć nową przed upływem terminu.

**Rozliczenie.** Backend sprawdza podpis powiadomienia, sprzedawcę, POS, sesję, walutę oraz obie kwoty i wywołuje `transaction/verify`. Jeżeli odpowiedź tego wywołania została utracona, backend sprawdza w API operatora, czy dokładnie ta transakcja została już rozliczona. W jednej transakcji PostgreSQL księguje środki, przypisuje finansowanie do porcji i dodaje potwierdzenie do kolejki poczty. Powtórne powiadomienie jest bezpieczne. Dla opłaconej modyfikacji serwer sprawdza też wersję i termin dostawy przed zastosowaniem zmiany. [Dokumentacja powiadomień i sum kontrolnych](https://developers.przelewy24.pl/index.php?pl=)

**Wpłata wymagająca sprawdzenia.** Zweryfikowany przelew po terminie, do anulowanej próby lub do nieaktualnej dostawy otrzymuje stan `REVIEW`. Obsługa odczytuje identyfikatory płatności, zamówienia i wpłaty operatora. Dodatkowy przelew w tej samej sesji ma własny wpis `ADDITIONAL_TRANSFER` z numerem operatora w `event_key`.

```sql
SELECT id, order_id, modification_id, session_id, provider_transaction_id, amount_grosz
FROM payments WHERE provider = 'P24_SANDBOX' AND status = 'REVIEW';
SELECT payment_id, event_key, received_at FROM payment_events WHERE kind = 'ADDITIONAL_TRANSFER';
```

Obsługa uzgadnia identyfikatory i kwotę w panelu sandboxa oraz rozlicza zwrot. Dla wpłaty w stanie `REVIEW` administrator może następnie wywołać `POST /api/v1/admin/payments/{payment_id}/confirm-return`. Backend sam sprawdza w P24 stan zwrotu (3), numer, sesję, kwotę i walutę. Po potwierdzeniu zapisuje decyzję w historii i zamyka próbę. Rozliczenie nie uruchamia dostaw po terminie.

W Androidzie otwórz **Płatności i dopłaty** lub szczegóły zamówienia. Dla wpłaty Przelewy24 Sandbox ze statusem **Do wyjaśnienia** wybierz **Sprawdź zwrot w sandboxie**. Porównaj numer zamówienia i kwotę, a następnie wybierz **Sprawdź i zapisz wynik**. Przycisk sprawdza zwrot wykonany wcześniej u operatora. Jeśli operator nie potwierdzi zwrotu, sprawa pozostaje otwarta.

## Zestawienie płatności administratora

Na zweryfikowanym koncie administratora wybierz **Start → Centrum dowodzenia dzika → Płatności i dopłaty**. Ekran domyślnie pokazuje dzisiejsze próby. Wybierz dzień lub przedział dat i naciśnij **Pokaż zestawienie**. Każda próba ma własny identyfikator, datę, rodzaj, kwotę, operatora i aktualny status. Przy ponowieniu płatności może wystąpić kilka pozycji tego samego zamówienia. Zakup w całości pokryty punktami nie tworzy próby pieniężnej.

Zakres odnosi się do chwili utworzenia próby w strefie Europe/Warsaw. Ponieważ weryfikacja może nastąpić później, raport rozliczonych wpłat w statystykach sprzedaży może przypisać tę samą wpłatę do innego dnia. W zestawieniu pozycje demonstracyjne mają osobne oznaczenie. Przycisk **Szczegóły zamówienia** otwiera zamówienie zarówno dla wpłaty, jak i dla dopłaty za zmianę. Powrót zachowuje zakres i stronę listy.

`GET /api/v1/admin/payments` wymaga roli `ADMIN` oraz dat `from` i `to` w formacie RRRR-MM-DD. Daty graniczne są włączne. Parametry `limit` i `cursor` dzielą listę na strony od najnowszej próby. Odpowiedź zawiera identyfikator i numer powiązanego zamówienia. Przy dopłacie zwraca też `modification_id`. Oczekująca próba po upływie terminu zamówienia lub zmiany otrzymuje w odczycie status `EXPIRED`.

## Lista dostaw administratora

W **Centrum dowodzenia dzika** wybierz **Dostawy na dzień**. Ekran początkowo pokazuje bieżący dzień według czasu w Warszawie. Zmiana daty wczytuje pierwszą stronę. **Szczegóły dostawy** rozwijają menu i historię tylko tej pozycji. Przycisk z numerem zamówienia otwiera pełne rozliczenie. Po powrocie aplikacja zachowuje datę i stronę listy.

- `GET /api/v1/admin/deliveries` wymaga daty `date` w formacie RRRR-MM-DD. Zwraca opłacone, zaplanowane i zrealizowane dostawy według aktualnego terminu. Anulowane dostawy można nadal przejrzeć w historii zamówienia. Lista jest uporządkowana według czasu utworzenia zamówienia, a przy remisie według identyfikatora dostawy. Parametry `limit` i `cursor` dzielą listę na strony.
- Każda pozycja zawiera numer zamówienia, odbiorcę, dietę, kaloryczność, stan dnia oraz adres i wskazówki zapisane dla tej dostawy. Zatwierdzona zmiana adresu lub terminu jest widoczna po odświeżeniu. Zablokowany termin oznacza, że minął czas na zmianę zaplanowanej dostawy.
- `GET /api/v1/admin/deliveries/{day_id}` zwraca szczegóły opłaconej dostawy, w tym aktualne porcje i historię modyfikacji. Oba odczyty wymagają zweryfikowanego konta administratora.

## Raport produkcyjny

Na zweryfikowanym koncie administratora otwórz **Centrum dowodzenia dzika → Raport produkcyjny**, ustaw dzień lub przedział dat i wybierz **Pokaż zestawienie**. Wiersz określa dzień dostawy, rodzaj diety, kaloryczność całego zestawu, nazwę posiłku, liczbę porcji i ich łączną masę w gramach. Ten sam posiłek dla dwóch kaloryczności pojawia się w dwóch wierszach.

Raport pokazuje porcje do przygotowania w opłaconych dostawach o statusie zaplanowanym. Po zrealizowaniu lub anulowaniu dostawy jej porcje znikają. Backend sumuje masy zapisane dla aktualnie włączonych posiłków. Zatwierdzona zmiana dnia, diety, kaloryczności lub składu posiłków jest widoczna po wybraniu **Odśwież raport**. Zmiana oczekująca na dopłatę wpływa na raport po rozliczeniu i zastosowaniu.

`GET /api/v1/admin/production-summary` wymaga roli `ADMIN` oraz dat `from` i `to` w formacie RRRR-MM-DD. Obie daty należą do okresu. Opcjonalne `limit` i `cursor` dzielą wynik na strony. Wartość `next_cursor` wskazuje kolejną stronę tego samego okresu. Pusta lista oznacza brak zaplanowanych porcji w podanym przedziale.

## Zapotrzebowanie kuchni

W **Centrum dowodzenia dzika** wybierz **Zapotrzebowanie kuchni**, ustaw jeden dzień albo przedział i wybierz **Pokaż zestawienie**. Jedna dieta na jeden dzień dostawy liczy się jako jeden zestaw. Wybór diety zawęża liczbę zestawów, posiłków i składników. Wybór kategorii zawęża listę składników. Podsumowanie według rodzaju diety obejmuje cały wybrany okres.

Backend pobiera opłacone dostawy w terminie od pierwszej do ostatniej wskazanej daty włącznie. Uwzględnia bieżącą datę i wariant dostawy oraz zapisane porcje po zatwierdzonych zmianach. Pomija anulowane dni i posiłki wyłączone z dostawy. Za okres historyczny obejmuje również zrealizowane dostawy. **Odśwież zestawienie** pobiera aktualny stan.

Podstawą obliczeń są zapisane gramy składnika po przeskalowaniu porcji. Backend sumuje je po identyfikatorze składnika. Ilości od 1000 g wyświetla w kilogramach. W katalogu jajo kurze ma planistyczny przelicznik 50 g masy jadalnej na sztukę. Backend wyznacza całe sztuki do przygotowania po zsumowaniu gramów dla wybranego okresu i diety. Łączna masa netto pozostaje widoczna przy liczbie sztuk. Nowy katalog otrzymuje współczynnik podczas importu, a istniejący przez migrację `0011_kitchen_units`. Migracje uruchamia się z głównego katalogu projektu poleceniem `.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head`.

- `GET /api/v1/admin/ingredient-demand` przyjmuje wymagane daty `from` i `to`, opcjonalne `diet_id`, `category`, `limit` i `cursor`. Dostępne kategorie i diety zwraca API. Po zmianie filtra zacznij od pierwszej strony.
- `GET /api/v1/admin/ingredient-demand/export` przyjmuje te same daty i filtry. Eksport pobiera aktualną listę ze wszystkich stron. CSV używa UTF-8, przecinka między polami i kropki dziesiętnej. Obok gramów podaje ilość dla kuchni, jednostkę, kategorię i przelicznik dla sztuk. Pusty raport zawiera nagłówek.
- Obie operacje wymagają zweryfikowanego konta administratora. W Androidzie wybór miejsca zapisu otwiera systemowe okno plików.

## Statystyki administratora

**Start → Centrum dowodzenia dzika** pokazuje bieżący stan kont i dostaw oraz sprzedaż od początku działalności. Użyj **Wybierz okres**, aby zawęzić statystyki sprzedaży, rozliczeń i ranking diet. Obie daty graniczne należą do okresu. Przycisk **Pokaż cały okres** przywraca pełną historię.

- Liczba zarejestrowanych użytkowników obejmuje istniejące konta obu ról. Zweryfikowany użytkownik ma potwierdzony e-mail. Aktywny klient ma co najmniej jedno zamówienie w stanie opłaconym lub aktywnym.
- Dostawy na dziś i jutro obejmują opłacone, zaplanowane lub już zrealizowane terminy przypadające na dany dzień w Polsce. Przyszłe dostawy to zaplanowane terminy aktywnych zamówień po dzisiejszej dacie. Licznik anulowań obejmuje anulowane dostawy opłaconych zamówień.
- Datą zakupu jest chwila opłacenia zamówienia. Każdy zakup po pierwszym to ponowne zamówienie, również gdy pierwszy zakup przypada przed początkiem okresu. Powracający klient liczy się w okresie tylko raz. Ranking grupuje opłacone zakupy według pierwotnej diety, łącznie dla jej kaloryczności.
- Dla rozliczeń decyduje chwila weryfikacji płatności lub wydania punktów. Dopłaty P24 Sandbox są częścią sumy wpłat sandbox. Wpłaty demonstracyjne mają osobną pozycję. Wykorzystanie punktów obejmuje księgowania wydania przy zakupie i zmianach dostaw.
- `GET /api/v1/admin/dashboard` zwraca dzień operacyjny w strefie Europe/Warsaw, liczniki bieżące i dane sprzedaży za cały okres. `GET /api/v1/admin/statistics?from=RRRR-MM-DD&to=RRRR-MM-DD` zwraca dane sprzedaży za wskazany okres. Oba odczyty wymagają zweryfikowanego konta administratora.

## Zamówienia w panelu administratora

Na zweryfikowanym koncie administratora wybierz **Start → Centrum dowodzenia dzika → Zamówienia klientów**. Lista pokazuje zamówienia od najnowszego. Wybierz **Wyszukaj lub filtruj**, podaj fragment numeru zamówienia, nazwę diety, miasto, zakres dat dostawy lub status i wybierz **Zastosuj filtry**. Daty graniczne są włączne. Przy połączeniu daty, diety i miasta wszystkie te kryteria muszą pasować do tej samej dostawy.

W **Szczegółach zamówienia** znajdziesz dane kontaktowe klienta, pierwotną dietę i kaloryczność, cenę po rabacie, punkty i próby płatności, w tym dopłaty. Rozwiń datę dostawy, aby zobaczyć przypisany adres i instrukcje, posiłki, rozliczoną wartość oraz historię zmian i anulowań. Aplikacja pobiera terminy po siedem. Powrót do listy zachowuje filtry i stronę wyników.

- `GET /api/v1/admin/orders` obsługuje `number`, `status`, `diet`, `city`, `from`, `to`, `user_id`, `limit` i `cursor`. Wyszukiwanie tekstowe dopasowuje fragment bez rozróżniania wielkości liter. Zmiana filtrów wymaga pobrania pierwszej strony.
- `GET /api/v1/admin/orders/{order_id}` zwraca zamówienie, dostawy i płatności. Opcjonalne `days_limit` i `days_cursor` dzielą dostawy na strony. Wartość `next_days_cursor` wskazuje kolejną stronę. Obie operacje wymagają roli `ADMIN` i odczytują dane z PostgreSQL.

## Klienci w panelu administratora

Na zweryfikowanym koncie administratora otwórz **Start → Centrum dowodzenia dzika → Klienci**. Wyszukaj klienta po fragmencie imienia i nazwiska lub adresu e-mail. Lista obejmuje również konta oczekujące na weryfikację i osoby bez zamówień. Wybierz **Szczegóły klienta**, aby zobaczyć datę rejestracji, stan konta, dostępne punkty i historię zamówień. Każde zamówienie można otworzyć.

- `GET /api/v1/admin/users` przyjmuje `q`, `limit` i `cursor`. Wyniki są uporządkowane od najnowszej rejestracji.
- `GET /api/v1/admin/users/{user_id}` zwraca dane klienta, statystyki i saldo punktów. Historię pobiera `GET /api/v1/admin/orders?user_id={user_id}`.
- Każde opłacone zamówienie po pierwszym to ponowny zakup. Anulowanie dostawy nie usuwa zakupu z historii. Liczniki dostaw pokazują pierwotną liczbę zamówionych dni i aktualny podział na zaplanowane, zrealizowane i anulowane.
- Najczęściej wybieraną dietę wyznacza liczba opłaconych zamówień, łącznie dla wszystkich jej kaloryczności. Przy remisie decyduje ostatni zakup. Wpłaty obejmują zweryfikowane kwoty i dopłaty w P24 Sandbox. Wpłaty demonstracyjne mają osobny licznik.
- Licznik przedłużeń z wiadomości obejmuje opłacone zakupy po potwierdzeniu linku lub kodu z e-maila. Licznik zastosowanego rabatu obejmuje zakupy, w których wybrano rabat za przedłużenie. Jedno zamówienie może zwiększyć oba liczniki. Starsze zakupy powiązane z ofertą, dla których brakuje informacji o użyciu linku, mają osobną pozycję.

## Statystyki własnych zakupów

Na zweryfikowanym koncie klienta wybierz **Start → Historia zamówień → Moje statystyki zakupów**. Sekcja podsumowuje całą historię konta, również po zakończeniu aktywnej diety. **Odśwież statystyki** ponownie pobiera dane. Bez opłaconych zamówień wszystkie liczniki wynoszą zero.

`GET /api/v1/users/me/statistics` korzysta z tożsamości zalogowanego użytkownika. Odpowiedź obejmuje pięć pól.

| Pole | Znaczenie |
|---|---|
| `paid_orders` | Liczba zamówień z zapisaną datą opłacenia, również po późniejszym anulowaniu dostawy. |
| `repeat_orders` | Liczba opłaconych zakupów po pierwszym. |
| `scheduled_days` | Dostawy opłaconych zamówień w stanie zaplanowanym. |
| `completed_days` | Dostawy opłaconych zamówień oznaczone jako zrealizowane. |
| `spent_grosz` | Suma zweryfikowanych wpłat i dopłat P24 Sandbox za opłacone zamówienia, w groszach. Punkty, wpłaty demonstracyjne i nieudane próby są pomijane. |

## Historia zamówień i dostaw

W Androidzie wejdź w **Start → Historia zamówień**. Lista jest stronicowana i uporządkowana od najnowszego zakupu. Otwórz zamówienie, aby zobaczyć jego początkową konfigurację, rabat, punkty, rozliczone wpłaty Przelewy24 (łącznie z dopłatami) oraz liczbę dostaw zrealizowanych i anulowanych. Wpłaty z importu demonstracyjnego są oznaczone jako demonstracyjne. Wybór terminu otwiera zapisany adres, posiłki, historię zmian i rozliczenia tego dnia.

**Zamów tę dietę ponownie** otwiera aktualny katalog z wybraną dietą, poprzednim wariantem (jeśli wciąż jest dostępny) i początkową liczbą dni. Wybierz na nowo terminy, adres i punkty. Serwer pobiera aktualne jadłospisy i wycenia zakup. Jeśli dieta została wycofana, przycisk prowadzi do wyboru innej diety.

Poniższy przykład odczytuje pierwszą dostawę zamówienia demonstracyjnego i pokazuje kolejno zmianę diety oraz późniejsze anulowanie dnia.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$token = .\.venv\Scripts\python backend/demo_access.py
$headers = @{Authorization="Bearer $token"}
$active = (Invoke-RestMethod "$base/orders/active" -Headers $headers).items
$demo = $active | Where-Object number -eq 'DEMO-31'
$url = "$base/orders/$($demo.id)"
$order = Invoke-RestMethod $url -Headers $headers
$firstDay = (Invoke-RestMethod "$url/days?limit=1" -Headers $headers).items[0]
$detail = Invoke-RestMethod "$url/days/$($firstDay.id)" -Headers $headers
$detail.change_history | Select-Object kind, refund_units
```

`GET /api/v1/orders` zwraca zamówienia od najnowszego, a lista dostaw zaczyna się od najwcześniejszej daty. Parametry `from` i `to` obejmują podane daty i można użyć każdego osobno. Kolejną stronę pobiera się z parametrem `cursor` równym `next_cursor`, zachowując filtry. Po upływie terminu płatności odczyt pokazuje status `EXPIRED`. Sam odczyt nie zmienia salda.

Nowe zamówienia przechowują opis i skład posiłków oraz adres z chwili zakupu. Starszy zestaw demonstracyjny odtwarza brakujący opis z zapisanego składu i uzupełnia brakujące pola adresowe danymi fikcyjnego adresu. Wartości `refund_units` 1700 i 5525 w przykładzie oznaczają odpowiednio 17,00 i 55,25 pkt.

## Zmiana pojedynczej dostawy w Androidzie

Na ekranie Start wybierz zamówienie i dzień w kalendarzu, a następnie **Szczegóły i zmiany dostawy**. Ten sam ekran jest dostępny przez **Historia zamówień → Szczegóły zamówienia → termin dostawy**. Informacja o możliwości edycji pochodzi z FastAPI i uwzględnia termin graniczny oraz stan zamówienia.

**Zmień lub anuluj dostawę** pozwala wybrać inną dietę przy tej samej kaloryczności, zmienić kaloryczność, usunąć albo przywrócić posiłek, wskazać zapisany adres, przenieść dostawę lub anulować ten dzień. Przy ostatnim posiłku aplikacja proponuje anulowanie dostawy. Wybór trafia do wyceny z identyfikatorem dnia i jego wersją. Podsumowanie pokazuje proponowany termin, jadłospis, rzeczywistą kaloryczność, wartość przed zmianą i po zmianie oraz rozliczenie. Przy anulowaniu pokazuje zwrot do Leśnej Skarbonki.

Przy dopłacie można wpisać punkty albo wybrać **Użyj maksimum**. Po wybraniu innej liczby punktów naciśnij **Przelicz dopłatę**, aby uzyskać nową wycenę. Osobny przycisk zatwierdza zmianę lub anulowanie. Po utracie odpowiedzi ponowienie potwierdzenia wykorzystuje ten sam identyfikator wyceny i klucz idempotencji. Odświeżenie szczegółów pobiera bieżącą wersję dostawy.

Gdy pozostaje kwota pieniężna, szczegóły dostawy pokazują punkty wybrane na dopłatę, termin płatności i przycisk Przelewy24 Sandbox. Po ponownym otwarciu dnia aplikacja odczytuje z API oczekującą zmianę oraz ostatnią próbę płatności. Przycisk anulowania próby pozwala ponowić płatność w granicach terminu. Zweryfikowana dopłata uruchamia zmianę po stronie serwera. [Konfiguracja sandboxa](#przelewy24-sandbox)

## Potwierdzenie zmiany dostawy

Dla dnia z `can_modify=true` klient wysyła rodzaj zmiany i bieżącą wersję dnia do `POST /api/v1/orders/{order_id}/days/{day_id}/modification-quote`. Po pokazaniu propozycji i zaakceptowaniu jej przez użytkownika wysyła `{"quote_id":"<UUID wyceny>"}` pod ten sam adres dnia z końcówką `/modify`. Wycena rodzaju `CANCEL_DAY` wymaga końcówki `/cancel`. Potwierdzenie wymaga nagłówka `Idempotency-Key` z UUID. Przy ponowieniu klient zachowuje klucz, adres i treść żądania.

Wynik `APPLIED` oznacza zaksięgowanie zmiany. Można wtedy odświeżyć szczegóły dostawy i historię. Wynik `PENDING_PAYMENT` podaje pozostałą kwotę w groszach. Do czasu zweryfikowania dopłaty obowiązuje dotychczasowa dostawa. Dopłatę obsługuje [Przelewy24 Sandbox](#przelewy24-sandbox).

## Rabat za przedłużenie

Worker (`python backend/worker.py`) sprawdza aktualny plan opłaconych zamówień. Na trzy dni kalendarzowe przed ostatnią zaplanowaną dostawą, według czasu w Warszawie, kolejkuje jedną ofertę na zamówienie. Przed przekazaniem wiadomości do SMTP ponownie sprawdza termin i odbiorcę. Link jest ważny 168 godzin od wysyłki. Jeśli po przekazaniu treści SMTP wynik doręczenia jest niejednoznaczny, worker zapisuje próbę do wyjaśnienia i umożliwia użycie ewentualnie doręczonego linku.

- **Telefon z Android App Links.** Ustaw wspólną domenę HTTPS w `PUBLIC_BASE_URL` i `dietaApiOrigin` oraz odcisk podpisu aplikacji w `ANDROID_APP_CERT_SHA256`. Przycisk **Przedłuż dietę** prowadzi do `/przedluz-diete`. Po zalogowaniu aplikacja sprawdza ofertę na koncie adresata. Następnie klient wybiera dietę, kaloryczność, liczbę dni, adres i terminy.
- **Lokalny Mailpit.** Otwórz przycisk z wiadomości w przeglądarce komputera. Skopiuj kod, zaloguj się na to samo konto w emulatorze i wybierz **Start → Promocje → Otwórz ofertę z e-maila**. Dostępną ofertę można też wybrać na ekranie Start lub w historii, w szczegółach zamówienia źródłowego.
- **Wycena.** FastAPI stosuje wyższy z rabatów ilościowego i promocyjnego. Przy remisie wybiera ilościowy i zachowuje ofertę. Punkty można wykorzystać po naliczeniu rabatu. Gdy wygrywa 10% za przedłużenie, płatność oczekująca rezerwuje promocję najpóźniej do jej wygaśnięcia. Dopiero opłacenie zamówienia zużywa ofertę.
- **API.** `GET /api/v1/promotions/available` zwraca stronicowaną listę ofert właściciela. `POST /api/v1/promotions/validate` przyjmuje token w polu `token` i zwraca identyfikator promocji oraz termin ważności. Sprawdzenie tokena nie zużywa oferty. Kreator przekazuje `promotion_id` do wyceny.

## Zmiana kilku dostaw

Przed użyciem tej funkcji zaktualizuj bazę do rewizji `0010_group_changes` poleceniem `.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head`.

W kalendarzu lub szczegółach zamówienia w historii wybierz **Zmień wybrane dostawy**. Dla każdego wybranego terminu ustaw zmianę diety, kaloryczności, posiłku, adresu lub daty. W ramach jednego potwierdzenia można wybrać różne zmiany dla różnych dni. Przenoszone dostawy wymagają osobnych, dostępnych dat. Wybierz **Sprawdź wspólną wycenę**. Podsumowanie pokazuje proponowane menu i rozliczenie każdego dnia, łączny zwrot punktów oraz dopłatę. Możesz wykorzystać dostępne punkty i przeliczyć kwotę do zapłaty. Punkty z tej operacji trafią do portfela po zastosowaniu zmian.

- `POST /api/v1/orders/{order_id}/modify-days/quote` przyjmuje listę `days` oraz opcjonalne `requested_point_units` dla całej grupy. Każdy element zawiera `day_id` i obiekt `change` z wersją dostawy, rodzajem zmiany i jej parametrem. Serwer wylicza całą grupę w jednym spójnym odczycie.
- `POST /api/v1/orders/{order_id}/modify-days` przyjmuje `quote_id` i nagłówek `Idempotency-Key`. Serwer ponownie sprawdza zaznaczone dni. Jeśli któryś zmienił się od wyceny, trzeba pobrać nową wycenę. Ponowienie tego samego potwierdzenia po utracie odpowiedzi zwraca poprzedni wynik.
- `GET /api/v1/orders/{order_id}/modify-days/{change_id}` zwraca aktualny stan potwierdzonej zmiany, termin i ostatnią próbę płatności. Przy dopłacie pieniężnej cała grupa oczekuje na zweryfikowaną płatność Przelewy24 Sandbox. Opłacenie można wznowić z ekranu wyniku lub ze szczegółów objętej zmianą dostawy.

## Anulowanie kilku dostaw

W Androidzie otwórz kalendarz na ekranie Start lub szczegóły zamówienia w historii i wybierz **Anuluj wybrane dostawy**. Zaznacz terminy, wybierz **Sprawdź łączny zwrot** i sprawdź daty oraz liczbę punktów. Przycisk **Potwierdź anulowanie wybranych dostaw** zatwierdza całą grupę. Po wygaśnięciu wyceny pobierz nową. Jeśli po potwierdzeniu połączenie zostanie przerwane, wróć do tej samej operacji w szczegółach zamówienia. Aplikacja ponowi żądanie z tym samym identyfikatorem i pokaże rozliczenie dla każdego dnia.

Przebieg w API

1. Z listy dni jednego zamówienia wybierz dostawy z `can_cancel=true`. Dla każdego wybranego dnia zachowaj jego identyfikator i wersję.
2. Wyślij `POST /api/v1/orders/{order_id}/cancel-days/quote` z treścią w postaci `{"days":[{"day_id":"<UUID pierwszej dostawy>","version":1},{"day_id":"<UUID drugiej dostawy>","version":2}]}`. Numery wersji pochodzą z listy dostaw. Powtórzenie identyfikatora, także z inną wersją, daje HTTP 422.
3. Przed potwierdzeniem pokaż zwróconą listę i łączny zwrot `refund_units` (100 jednostek to 1 pkt). Wycena jest ważna 15 minut.
4. Po zgodzie klienta wyślij `POST /api/v1/orders/{order_id}/cancel-days` z treścią `{"quote_id":"<UUID wyceny grupowej>"}` i nagłówkiem `Idempotency-Key`. Wynik `changes` podaje identyfikator dnia i kwotę zwrotu za każdą dostawę. Wszystkie pozycje mają wspólny identyfikator operacji.

Jeśli choć jeden dzień został w międzyczasie zmieniony albo minął termin jego anulowania, cała transakcja jest wycofywana. Po konflikcie odśwież listę i uzyskaj nową wycenę dla aktualnego wyboru. Po utracie odpowiedzi ponów to samo potwierdzenie z pierwotnym kluczem.

## Leśna skarbonka

W Androidzie zaloguj się na zweryfikowane konto klienta. Wybierz zakładkę **Punkty** lub przycisk **Otwórz Leśną skarbonkę** na ekranie Start. Na górze zobaczysz dostępne punkty, równowartość w złotych, rezerwacje i najbliższy termin wygaśnięcia. Przycisk **Przejdź do katalogu diet** otwiera konfigurator zakupu.

- **Partie** pokazują datę przyznania, kwotę początkową, pozostałą, zarezerwowaną i datę wygaśnięcia.
- **Wygasające** pozwalają wybrać okres 7 lub 30 dni.
- **Historia** pokazuje zaksięgowane przyznania, wykorzystania, przywrócenia i wygaśnięcia. Numer zamówienia i rodzaj zmiany są widoczne, jeśli istnieje powiązanie w księdze punktów. Przycisk **Odśwież skarbonkę** pobiera ponownie saldo i wraca do pierwszej strony wybranej listy.

Zalogowany klient może odczytać swój portfel poniższymi poleceniami. Przykład używa lokalnego konta demonstracyjnego i wyświetla saldo w punktach.

```powershell
$base = 'http://127.0.0.1:8000/api/v1/loyalty'
$token = .\.venv\Scripts\python backend/demo_access.py
$headers = @{Authorization="Bearer $token"}
$wallet = Invoke-RestMethod "$base/wallet" -Headers $headers
'Dostępne {0:N2} pkt, zarezerwowane {1:N2} pkt' -f ($wallet.available_units / 100), ($wallet.reserved_units / 100)
(Invoke-RestMethod "$base/lots" -Headers $headers).items
(Invoke-RestMethod "$base/expiring?within_days=30" -Headers $headers).items
(Invoke-RestMethod "$base/transactions" -Headers $headers).items
```

Portfel odejmuje aktywne rezerwacje od salda dostępnego na kolejny zakup. Przykładowo partia o saldzie 1700 jednostek, z czego 500 zarezerwowano, daje do wydania 12,00 pkt, czyli 12,00 zł. Dla pustego portfela podsumowanie zwraca zera i pomija najbliższą datę wygaśnięcia.

Lista partii zaczyna się od najbliższego terminu wygaśnięcia. Pole `expiring_30d_units` sumuje niewydane punkty z partii wygasających od jutra do trzydziestego dnia włącznie, także te chwilowo zarezerwowane. Z początkiem daty `expires_on` w Warszawie partia wypada z salda. Historia zachowuje zaksięgowane przyznania, wydatki, przywrócenia i wygaśnięcia, od najnowszego wpisu.

Listy obsługują `limit` od 1 do 100 (domyślnie 30). Aby pobrać kolejną stronę, przekaż wartość `next_cursor` jako parametr `cursor` tego samego zapytania. Po zmianie zakresu lub rozpoczęciu kolejnego dnia pobierz listę wygasających partii od początku.

## Worker punktów

Po przygotowaniu bazy i migracji uruchom worker z katalogu projektu w osobnym terminalu.

```powershell
.\.venv\Scripts\python backend/worker.py
```

Proces korzysta z tej samej bazy i pliku `.env` co API. Sprawdza co minutę, czy przypada nowy cykl godzinowy według czasu w Warszawie. Tryb `python backend/worker.py --once` obsługuje bieżący okres i jedną partię kolejki poczty. Zadania dostaw i portfeli zapisują osobne wyniki w `scheduled_job_runs`. Wyniki księgowania trafiają do historii portfela. Portfel i wycena zakupu wykluczają partię już od początku daty wygaśnięcia, również pomiędzy cyklami workera.

Worker zwalnia przeterminowane rezerwacje i księguje pojedynczy wpis `EXPIRE` dla pozostałego salda wygasłej partii. Każdy portfel rozlicza w osobnej transakcji. Po przerwie przetwarza także zaległe wygaśnięcia. Przypomnienia przygotowuje 30 i 7 dni przed końcem ważności. Jeśli termin minął w czasie przerwy, wybiera najnowszy nadal aktualny próg. Przykładowo na pięć dni przed wygaśnięciem przygotowuje tylko przypomnienie z progu siedmiodniowego.

Zlecenie w `notification_outbox` z szablonem `POINTS_EXPIRING` odnosi się do jednej partii i jednego progu przypomnienia. Worker ponownie sprawdza aktualność przypomnienia i zweryfikowany adres przed przekazaniem treści do SMTP.

## Zamykanie dostaw

Zadanie `delivery_completion` działa w tym samym procesie. W każdym cyklu godzinowym wyszukuje zaplanowane dostawy opłaconych zamówień, których data już minęła w strefie Europe/Warsaw. Pierwszy cykl po północy obejmuje wczorajszą dostawę, a po przerwie także wszystkie wcześniejsze zaległości. Bieżący dzień pozostaje zaplanowany.

Worker rozlicza dostawy klienta w jednej transakcji. Gdy przynajmniej jeden dzień jest zrealizowany i nie ma już dni zaplanowanych, zapisuje zamówienie jako zakończone. Pole `completed_at` zawiera chwilę zamknięcia przez worker. Anulowane dni zachowują swój status. W historii klienta pozostają dane diety i posiłków obowiązujące po ostatniej zmianie dostawy.

## Kontrola spójności jadłospisów

Worker co godzinę sprawdza ciągłość wersji od dzisiejszej daty w Warszawie do ostatniej daty w skonfigurowanym kalendarzu dostaw. Daty odniesienia kolejnych wersji muszą wyznaczać ten sam dzień cyklu. Dla każdej aktywnej diety kontrola obejmuje 28 dni, pięć kategorii posiłków i siedem wariantów od 1000 do 2500 kcal. Korzysta z receptur i obliczeń API, w tym z ograniczeń składników, gramatury i makroskładników. Porównuje też zestawy kolejnych dni, łącznie z przejściem z dnia 28 na dzień 1.

Wynik zadania `menu_cycle_integrity` jest w `scheduled_job_runs`. Przy niespójności worker zapisuje `FAILED`, podaje pierwszy wykryty problem w logu i ponawia kontrolę w kolejnym przebiegu. Po poprawieniu danych można od razu przeprowadzić osobny odczyt diagnostyczny. Polecenie zwraca kod 0 przy poprawnym katalogu lub 1 przy błędzie i nie zapisuje wyniku do historii zadań.

```powershell
.\.venv\Scripts\python backend/worker.py --check-menu-cycles
```

## Poczta SMTP i lokalny Mailpit

Z katalogu projektu uruchom bazę i Mailpit, a po migracjach uruchom worker. Przy domyślnej konfiguracji wiadomości można obejrzeć w lokalnym panelu. [Skrzynka Mailpit](http://127.0.0.1:8025)

```powershell
docker compose up -d db mailpit
.\.venv\Scripts\python backend/worker.py
```

Mailpit przyjmuje pocztę na porcie 1025. Panel na porcie 8025 i port SMTP są przypisane do interfejsu lokalnego. Wiadomości pozostają w wolumenie Compose. [Obraz i porty Mailpit](https://mailpit.axllent.org/docs/install/docker/)

| Zmienna środowiskowa | Konfiguracja |
|---|---|
| `SMTP_MODE` | Domyślnie `mailpit`. Dla serwera zewnętrznego wybierz `starttls` lub `ssl`. |
| `SMTP_HOST`, `SMTP_PORT` | Lokalnie `127.0.0.1` i `1025`. Dla serwera zewnętrznego ustaw nazwę hosta. Domyślne porty to 587 dla STARTTLS i 465 dla TLS od początku połączenia. |
| `SMTP_FROM` | Lokalnie `powiadomienia@dieta-udzika.test`. Dla zewnętrznego SMTP podaj adres nadawcy obsługiwany przez serwer. |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | Jeśli serwer wymaga logowania, podaj oba ustawienia przez środowisko lub lokalny plik `.env`. |

Worker obsługuje do 50 pozycji na przebieg. Tworzy polskie wiadomości HTML i tekstowe o potwierdzeniu zamówienia, zastosowanej zmianie lub anulowaniu dostaw, przyznaniu punktów oraz ich zbliżającym się wygaśnięciu. Tabela `email_notifications` przechowuje numer, czas i wynik każdej próby. Przed przekazaniem treści zapisuje również identyfikator nagłówka `Message-ID`, wspólny dla ponowień.

| Stan kolejki | Znaczenie |
|---|---|
| `PENDING` | Oczekuje na próbę. Po błędzie tymczasowym odstępy wynoszą 1, 2, 4 i 8 minut, łącznie do pięciu prób. |
| `CAPTURED` / `ACCEPTED` | Mailpit potwierdził przyjęcie do lokalnej skrzynki lub skonfigurowany zewnętrzny serwer SMTP potwierdził przyjęcie wiadomości. |
| `SKIPPED` / `FAILED` | Treść lub odbiorca utraciły aktualność, wystąpił błąd trwały albo wyczerpano próby. Dokładny wynik jest w historii prób. |
| `REVIEW` | Po rozpoczęciu przekazywania treści zabrakło jednoznacznego wyniku. Worker wstrzymuje ponowienia. Identyfikator z próby pozwala sprawdzić wiadomość w Mailpit lub dzienniku serwera SMTP. |

## Rejestracja i weryfikacja

Po zainstalowaniu zależności backendu i ustawieniu `ACCESS_TOKEN_SECRET` w lokalnym pliku `.env` uruchom usługi i zastosuj migracje.

```powershell
docker compose up -d --wait db mailpit
.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head
```

Uruchom API i worker w osobnych terminalach według instrukcji powyżej. W Android Studio wybierz wersję debug i emulator. Na ekranie powitalnym wybierz **Załóż konto**. Emulator używa `http://10.0.2.2:8000`, a link w Mailpit otwiera się w przeglądarce komputera pod `http://127.0.0.1:8000`. Do połączenia telefonu lub kompilacji wydania ze zdalnym API ustaw właściwość Gradle `dietaApiOrigin` na publiczny adres HTTPS. Ustaw też `PUBLIC_BASE_URL` z tym samym adresem w środowisku backendu i workera. Poza lokalnym Mailpit link wymaga HTTPS. Przy skonfigurowanym Android App Links i odcisku certyfikatu w ANDROID_APP_CERT_SHA256 ścieżkę /potwierdz-email może obsłużyć aplikacja. Otwórz wiadomość i dotknij **Potwierdź adres e-mail**. Dopiero odpowiedź 204 oznacza aktywację. Jeżeli sesja jest już otwarta, wróć na Start i odśwież dane. W razie wygaśnięcia linku na ekranie Start niezweryfikowanego konta można zlecić ponowną wysyłkę.

| Operacja API | Wynik |
|---|---|
| `POST /api/v1/auth/register` | Przyjmuje imię, nazwisko, datę urodzenia, e-mail, hasło i potwierdzenie zasad. Dla nowego adresu tworzy klienta `UNVERIFIED` i zleca wysyłkę. Zwraca pustą odpowiedź 202 również dla zajętego adresu. |
| `POST /api/v1/auth/resend-verification` | Przyjmuje `email` i odpowiada 202. Dla oczekującego konta wystawia nowy link i unieważnia poprzedni. Dla danego adresu kolejna próba jest możliwa po minucie. |
| `POST /api/v1/auth/verify-email` | Po kliknięciu przycisku na stronie sprawdza jednorazowy token i aktywuje konto. Sukces zwraca 204. Użyty, nieważny lub wygasły link zwraca 422. |

Link jest ważny 24 godziny. Samo otwarcie strony nie zużywa tokena. Konto po aktywacji jest gotowe do logowania. Rejestracja i potwierdzenie adresu nie wystawiają sesji.

## Logowanie i sesje

Po uruchomieniu bazy z migracjami i FastAPI wybierz **Zaloguj się** na ekranie powitalnym. Wpisz e-mail oraz hasło do własnego konta. Profil pokazuje dane użytkownika i rolę pobrane z serwera. Konto oczekujące na potwierdzenie adresu ma dostęp do własnego profilu. Zakupy wymagają aktywacji.

| Operacja | Zachowanie |
|---|---|
| `POST /api/v1/auth/login` | Przyjmuje `email` i `password`. Wystawia access token na 15 minut i losowy token odświeżania. Każde logowanie rozpoczyna oddzielną sesję ważną do 30 dni. |
| `POST /api/v1/auth/refresh` | Przyjmuje `refresh_token`. Wymiana wydaje nową parę tokenów z zachowaniem terminu końcowego sesji. Ponowne użycie zużytego tokena kończy sesję danego logowania. |
| `GET /api/v1/users/me` | Przyjmuje access token w nagłówku Bearer i zwraca profil jego właściciela. |
| `POST /api/v1/auth/logout` | Przyjmuje `refresh_token`, unieważnia całą wskazaną sesję i odpowiada 204. Ponowienie jest bezpieczne. |

Android trzyma access token w pamięci procesu, a token odświeżania szyfruje kluczem AES-GCM z Android Keystore. Po restarcie wymienia zapisany token. Wylogowanie offline natychmiast zamyka lokalny profil. Aplikacja zachowuje zaszyfrowany token do wysłania żądania wylogowania przy następnym połączeniu, gdy jest otwarta. Pozostałe urządzenia zachowują własne sesje.

## Odzyskiwanie i zmiana hasła

Zastosuj migracje do `0005_password_change` lub nowszej wersji i uruchom API oraz worker pocztowy. W **Zaloguj się → Nie pamiętasz hasła?** podaj adres e-mail. Aplikacja pokazuje ten sam komunikat dla zarejestrowanego i nieznanego adresu. W konfiguracji lokalnej otwórz link z Mailpit w przeglądarce komputera. Podaj nowe hasło dwukrotnie i wróć do logowania. Zalogowany użytkownik może wybrać **Profil → Zmień hasło** i podać aktualne hasło.

| Operacja | Wynik |
|---|---|
| `POST /api/v1/auth/forgot-password` | Przyjmuje `email` i odpowiada 202. Nowy link zastępuje poprzedni i wygasa po 30 minutach. Obowiązuje limit dla adresu e-mail i IP. |
| `POST /api/v1/auth/reset-password` | Przyjmuje `token` i `new_password`. Zużywa link przy zapisie hasła. |
| `POST /api/v1/users/me/change-password` | Wymaga sesji, `current_password` i `new_password`. Błędne aktualne hasło zwraca 403. |

Obie operacje zapisu hasła zwracają 204 i atomowo kończą wcześniejsze sesje na wszystkich urządzeniach. Worker wysyła powiadomienie o zmianie na potwierdzony adres. Formularz wymaga od 12 do 1024 znaków.

W środowisku HTTPS ustaw ten sam adres w `PUBLIC_BASE_URL` i właściwości Gradle `dietaApiOrigin`. Aby link otwierał formularz bezpośrednio w Androidzie, ustaw w środowisku API `ANDROID_APP_CERT_SHA256` na odcisk SHA-256 certyfikatu podpisującego instalowaną aplikację, zapisany jako pary szesnastkowe oddzielone dwukropkami. Możesz podać kilka odcisków oddzielonych przecinkiem. FastAPI udostępnia powiązanie pod `/.well-known/assetlinks.json`. Ten adres musi być dostępny przez HTTPS bez przekierowania. Przeglądarka korzysta z formularza pod `/reset-hasla`. [Konfiguracja Android App Links](https://developer.android.com/training/app-links/configure-assetlinks)

## Zmiana adresu e-mail

Przed uruchomieniem API i workera zastosuj migracje do `0006_email_change` lub nowszej wersji. W **Profil → Zmień adres e-mail** podaj nowy adres i aktualne hasło. Do potwierdzenia nadal używaj poprzedniego loginu.

Na telefonie z powiązaną domeną HTTPS link otwiera ekran potwierdzenia w aplikacji. W konfiguracji lokalnej otwórz link z Mailpit na komputerze. Strona pokaże kod, który można wkleić na ekranie **Mam kod z wiadomości** w aplikacji. Samo otwarcie wiadomości lub strony nie zużywa kodu.

| Operacja z sesją właściciela | Wynik |
|---|---|
| `POST /api/v1/users/me/change-email` | Przyjmuje `new_email` i `current_password`. Zwraca 202 po zapisaniu wniosku i zleceniu wysyłki linku ważnego przez 24 godziny. Błędne hasło zwraca 403, a niedostępny adres 422. |
| `POST /api/v1/users/me/confirm-email-change` | Przyjmuje `token` i po zatwierdzeniu zwraca 204. Link musi należeć do zalogowanego użytkownika. Przy konflikcie o adres jego unikalność rozstrzyga PostgreSQL. |

Po potwierdzeniu operacja w jednej transakcji zmienia login, kończy wcześniejsze sesje, zamyka linki resetowania hasła i zleca wysyłkę powiadomienia na poprzedni adres. Zaloguj się nowym adresem i dotychczasowym hasłem. Zmiana lub reset hasła przed potwierdzeniem anuluje oczekujący wniosek.

## Usuwanie konta

Po zastosowaniu migracji do `0007_history_redaction` lub nowszej wersji użytkownik może otworzyć **Profil → Usuń konto**. Aplikacja prosi o aktualne hasło, a następnie o osobne potwierdzenie z adresem wybranego konta.

| Wynik `DELETE /api/v1/users/me` | Znaczenie |
|---|---|
| 204 | Usunięcie zatwierdzone. Aplikacja kasuje lokalną sesję i wraca do logowania. |
| 401 lub 403 | Wymagana jest ważna sesja właściciela oraz jego aktualne hasło w polu `current_password`. |
| 409 z kodem `ACTIVE_ORDERS` | Konto ma opłacone, niezakończone zamówienie. |
| 409 z kodem `UNSETTLED_TRANSACTIONS` | Do rozliczenia pozostała płatność, dopłata, zdarzenie płatnicze lub rezerwacja punktów. |

Backend wykonuje operację w jednej transakcji. Dane logowania i adresy właściciela są usuwane albo zastępowane wartościami technicznymi. Zamówienia, kwoty płatności, rozliczenia punktów oraz historia dostaw pozostają powiązane wewnętrznymi identyfikatorami. Reguła integralności historii pozwala usunąć pola adresowe po oznaczeniu właściciela jako usuniętego. Zmiana kwot i pozostałych pól historii nadal podlega blokadzie.

## Panele po zalogowaniu

Android odczytuje rolę i status adresu przez `GET /api/v1/users/me`. Konto oczekujące na potwierdzenie może przeglądać publiczny katalog. Konto aktywne pobiera właściwy panel. Przycisk **Odśwież dane** ponawia pobranie profilu i danych startowych.

| Operacja | Dane |
|---|---|
| `GET /api/v1/users/me/dashboard` | Zamówienia właściciela w stanie `PAID` lub `ACTIVE`, zaplanowane dostawy od bieżącego dnia w Warszawie, dostępne środki i ważne promocje. Odczyty korzystają ze wspólnej transakcji. |
| `GET /api/v1/admin/dashboard` | Konta, aktywne zamówienia, dostawy, rozliczenia i ranking diet. [Opis wskaźników](#statystyki-administratora). Serwer wymaga aktywnego konta z potwierdzonym adresem i rolą `ADMIN`. |

Na ekranie Start z aktywnym zamówieniem wybierz numer zamówienia i termin dostawy. Aplikacja pobiera posiłki przypisane do tego dnia. **Przedłuż dietę** otwiera konfigurator z dostępną promocją dla danego zamówienia, jeśli taka istnieje. Po wyborze wariantu i liczby dni pobierz wstępną wycenę. **Wybierz adres i terminy** pozwala wskazać zapisany adres i wybrać dni ręcznie, dobrać kolejne dostępne dni lub zastosować przedział. **Pobierz wycenę dostaw** sprawdza daty w API i pokazuje cenę przed wykorzystaniem punktów oraz termin ważności oferty. Na podsumowaniu możesz wykorzystać punkty i złożyć zamówienie. [Zakup z punktami w Androidzie](#zakup-z-punktami-w-androidzie)
