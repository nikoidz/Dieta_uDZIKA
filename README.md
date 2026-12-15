# Dieta Udzika

Projekt akademicki cateringu dietetycznego. Klient wybiera dietę, kaloryczność, terminy i adres, a po zakupie może zmieniać pojedyncze dostawy lub całe grupy dni. Celem jest spójne rozliczenie tych decyzji w cenie zamówienia, portfelu punktów i planie produkcji kuchni. Administrator widzi klientów, zamówienia, płatności, dostawy, statystyki i raporty.

**Stan projektu.** Wykonano lokalne testy backendu, klienta Android i zakupu na emulatorze. Ekran powitalny prowadzi do logowania, rejestracji lub opcjonalnego demo z lokalnymi szkicami i przykładowym portfelem. Po zalogowaniu dane konta, katalog, wyceny i decyzje o dostawach pochodzą z API. Do potwierdzenia pozostały zewnętrzne integracje i pełny odbiór wizualny. [Stan prac](IMPLEMENTATION_STATUS.md) · [Plan](IMPLEMENTATION_PLAN.md) · [Scenariusz dla prowadzącego](docs/prezentacja.md)

## Dokumentacja techniczna i akademicka

| Obszar | Materiały |
|---|---|
| Architektura | [Komponenty, przepływ danych i wdrożenie](docs/architektura.md) · [9 diagramów sekwencji](docs/sekwencje.md) |
| Reguły biznesowe | [15 algorytmów z przykładami i odwołaniami do kodu](docs/algorytmy.md) |
| PostgreSQL | [ERD, słownik tabel i migracje](docs/database/slownik.md) · [Reguły transakcji](docs/database/model.md) · [11 zapytań SQL](docs/database/raporty.sql) |
| Android | [Palety, komponenty, nawigacja i zrzuty](docs/ui/interfejs.md) |
| API | [Kontrakt](docs/api/kontrakt.md) · [OpenAPI](docs/api/openapi.json) · [Przykładowe żądania](docs/api/examples/zakup-i-punkty.json) |
| Odbiór | [98 kryteriów akceptacji](docs/kryteria-akceptacji.md) · [Wyniki testów lokalnych i pomiar pokrycia](docs/testy.md) · [Przebieg prezentacji](docs/prezentacja.md) |

## Struktura i wymagania

| Ścieżka | Zawartość |
|---|---|
| `mobile/` | Kotlin, Jetpack Compose, Material 3, Hilt, Retrofit, OkHttp, Moshi, Navigation Compose, Coil, Gradle Wrapper 9.3.1 |
| `backend/` | Python 3.12, FastAPI, SQLAlchemy, Psycopg, Alembic, HTTPX, Pydantic Settings, worker, dane CSV, Pytest |
| `database/diagrams/`, `docs/` | Model DBML, dokumentacja, kontrakt i materiały prezentacyjne |
| `compose.yaml`, `backend/Dockerfile` | PostgreSQL 17, Mailpit i obraz aplikacji serwerowej |
| `render.yaml`, `.github/workflows/` | Konfiguracja zdalnego demo i CI/CD backendu |

Do lokalnego uruchomienia przygotuj Docker z Compose, PowerShell oraz Python 3.12 do wygenerowania konfiguracji i pracy poza kontenerami. Dla Androida potrzebne są Android Studio, JDK 25 dla procesu Gradle, SDK 37, Build Tools 36.0.0 i emulator lub urządzenie od API 26. Kod aplikacji używa poziomu Java 17. Pierwsze pobranie obrazów i zależności wymaga internetu. DBeaver jest opcjonalny. [Pierwszy start na nowym komputerze](START_TUTAJ.md)

## Lokalne API

1. Z katalogu głównego wykonaj [blok pierwszej konfiguracji](docs/api/uruchomienie.md#uruchomienie-w-docker-compose). Generuje lokalny plik `.env` na podstawie `.env.example`. Zachowaj istniejące hasło bazy i klucz podpisu. Nie publikuj pliku.
2. Polecenie `docker compose up -d --build` uruchamia PostgreSQL, a usługa `init` stosuje migracje Alembic do `head` i importuje katalog. Po niej startują FastAPI oraz worker. Samą bazę uruchomisz przez `docker compose up -d --wait db`. [Ręczne migracje, katalog i DBeaver](docs/database/uruchomienie.md)
3. W `docker compose ps -a` sprawdź, czy `init` zakończył się kodem 0. Otwórz [gotowość API](http://127.0.0.1:8000/health/ready), [Swagger UI](http://127.0.0.1:8000/docs) i [Mailpit](http://127.0.0.1:8025). Do diagnostyki służy `docker compose logs init api worker`.
4. Opcjonalnie załaduj dane konta prezentacyjnego poleceniem `docker compose exec api python demo.py --presentation`. Administratora utwórz osobno przez `docker compose exec api python bootstrap_admin.py`. [Pierwsze logowanie](docs/database/uruchomienie.md#konto-pokazowe-w-androidzie)

## Integracje i ograniczenia demo

- **Adresy.** W `.env` ustaw `GEOCODER_SEARCH_URL` na endpoint wyszukiwania prywatnego Nominatim dostępny dla API. Compose nie zawiera geokodera. Bez niego nie zweryfikujesz nowego adresu. [Konfiguracja zasięgu](docs/api/uruchomienie.md#adresy-i-zasięg-dostaw)
- **Poczta.** Lokalny Compose kieruje SMTP do `mailpit:1025`. Poza nim ustaw dla workera `SMTP_MODE=starttls`, port `SMTP_PORT=587`, `SMTP_HOST`, `SMTP_FROM`, `SMTP_USERNAME` i `SMTP_PASSWORD`. Zadbaj o dostępny dla odbiorcy `PUBLIC_BASE_URL`.
- **Przelewy24.** Wyłącznie dla sandboxa ustaw w API `P24_MERCHANT_ID`, `P24_POS_ID`, `P24_API_KEY` i `P24_CRC_KEY`. Podaj publiczny `PUBLIC_BASE_URL` HTTPS, aby operator mógł wysłać potwierdzenie. [Adresy i obsługa płatności](docs/api/uruchomienie.md#przelewy24-sandbox)
- **Render.** Po akceptacji kosztów połącz repozytorium z Blueprint z `render.yaml`, uzupełnij integracje i sprawdź `/health/ready`. W środowisku GitHub `demo` ustaw sekret `RENDER_API_KEY` i zmienne `RENDER_API_SERVICE_ID`, `RENDER_WORKER_SERVICE_ID`, `DEMO_API_ORIGIN`. Wdrożenie wymaga pomyślnego CI na chronionej gałęzi domyślnej. [Procedura i wycofanie](docs/deployment/render.md)

Używaj fikcyjnych danych. Przykładowe jadłospisy i wartości odżywcze służą demonstracji. Importowane płatności DEMO i lokalne powiadomienia nie dowodzą wykonania transakcji sandbox ani doręczenia do zewnętrznej skrzynki.

FastAPI udostępnia katalog, jadłospisy i kalendarz dostaw. Klient może wybrać adres, uzyskać wycenę z rabatem i punktami oraz potwierdzić zamówienie. Ponowienie potwierdzenia zwraca ten sam numer zamówienia. W historii zakupów klient może otworzyć konkretną dostawę i sprawdzić zamówione posiłki, adres oraz rozliczenie zmian. [Uruchomienie FastAPI, zakup i historia dostaw](docs/api/uruchomienie.md)

Osobny worker rozlicza wygasające punkty i obsługuje powiadomienia o zamówieniach, zmianach dostaw i punktach. Domyślną lokalną skrzynką jest Mailpit. [Uruchomienie workera i poczty](docs/api/uruchomienie.md#poczta-smtp-i-lokalny-mailpit)

## Uruchomienie Androida

Do pracy ze zdalnym demo służy konfiguracja Render dla API, workera i PostgreSQL. Przy budowaniu Androida parametr `dietaApiOrigin` wskazuje publiczny adres HTTPS wdrożonego API. [Konfiguracja hostingu i podłączenie Androida](docs/deployment/render.md)

Pipeline backendu w GitHub Actions sprawdza kod, testy i migracje PostgreSQL, buduje obraz oraz wdraża API i worker z tej samej wersji na Render. [Konfiguracja CI/CD i wycofanie wdrożenia](docs/deployment/render.md#github-actions-dla-backendu)

Zweryfikowany klient ma pięć zakładek. **Diety** otwierają katalog z wyszukiwaniem. **Kalendarz** grupuje dostawy ze wszystkich zamówień według daty. Dotknij karty zamówienia i rozwiń posiłek, aby zobaczyć jego skład, alergeny i makroskładniki. **Punkty** otwierają portfel, a **Profil** zawiera ustawienia konta. Administrator ma osobny pasek z zakładkami Start, Zamówienia, Klienci i Profil.

Po zalogowaniu **Start** wyświetla katalog z FastAPI, panel aktywnych zamówień albo podsumowanie administratora. W panelu klienta można przełączać zamówienia i dni dostaw, odczytać jadłospis, saldo oraz promocje. Wybór kolejnej diety lub przedłużenia prowadzi do katalogu i wstępnej wyceny. [Panele po zalogowaniu](docs/api/uruchomienie.md#panele-po-zalogowaniu)

Po wybraniu **Załóż konto** na ekranie powitalnym formularz korzysta z FastAPI i wysyła link aktywacyjny przez kolejkę pocztową. [Rejestracja z emulatora i konfiguracja adresów](docs/api/uruchomienie.md#rejestracja-i-weryfikacja)

Na ekranie powitalnym wybierz **Zaloguj się**. Po zalogowaniu w zakładce **Profil** można odczytać dane konta z FastAPI, zmienić motyw, wejść do pomocy i wylogować urządzenie. [Logowanie i sesje](docs/api/uruchomienie.md#logowanie-i-sesje)

Na ekranie logowania wybierz **Nie pamiętasz hasła?**, aby otrzymać jednorazowy link. Po zalogowaniu opcja **Zmień hasło** jest dostępna w Profilu. [Odzyskiwanie i zmiana hasła](docs/api/uruchomienie.md#odzyskiwanie-i-zmiana-hasła)

W **Profil → Zmień adres e-mail** można zmienić login. Link przychodzi na nowy adres, a po zatwierdzeniu poprzednia skrzynka otrzymuje powiadomienie. [Zmiana adresu e-mail](docs/api/uruchomienie.md#zmiana-adresu-e-mail)

W **Profil → Usuń konto** użytkownik podaje aktualne hasło i potwierdza decyzję. Aktywne zamówienia i otwarte rozliczenia blokują usunięcie. [Usuwanie konta](docs/api/uruchomienie.md#usuwanie-konta)

Lokalna baza PostgreSQL ma własny katalog, migracje i scenariusze rozliczeń. Dane demonstracyjne aplikacji Android nadal znajdują się na urządzeniu. [Uruchomienie bazy, DBeaver i testy](docs/database/uruchomienie.md)

Otwórz folder `mobile` jako projekt Android Studio. Zainstaluj Android SDK Platform 37 i Build Tools 36.0.0. Wybierz emulator lub telefon z Androidem 8.0 bądź nowszym i uruchom moduł `app`. Projekt korzysta z dołączonego Gradle Wrapper 9.3.1 oraz środowiska JDK dostarczanego z Android Studio. Przy pierwszej synchronizacji na nowym komputerze potrzebny jest dostęp do repozytoriów zależności.

Lokalny wariant debug emulatora używa `http://10.0.2.2:8000`. Na telefonie lub dla zdalnego demo podaj adres HTTPS bez ścieżki, np. z katalogu `mobile` wykonaj `.\gradlew.bat :app:assembleDebug "-PdietaApiOrigin=https://api.example.org"`, podstawiając rzeczywisty host. Do uruchamiania z IDE ustaw właściwość `dietaApiOrigin` w konfiguracji Gradle użytkownika i zsynchronizuj projekt. Wariant release wymaga skonfigurowanego adresu do połączeń z API.

## Uruchomienie testów po implementacji

Po [przygotowaniu środowiska Python i lokalnego PostgreSQL](docs/database/uruchomienie.md) wykonaj z katalogu głównego `.\.venv\Scripts\python -m pytest -q backend/tests`. [Osobne przebiegi, raporty i pokrycie](docs/testy.md)

W PowerShell, z katalogu `mobile`:

```powershell
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest
.\gradlew.bat :app:connectedDebugAndroidTest
```

Drugie polecenie wymaga uruchomionego emulatora lub urządzenia testowego. Pakiet do instalacji powstaje w `mobile/app/build/outputs/apk/debug/app-debug.apk`.

## Scenariusz na emulatorze

Do prezentacji z lokalnym FastAPI i PostgreSQL użyj `docker compose exec api python demo.py --presentation`. Konto pokazowe ma kilka zamówień, dostawy na dziś i jutro, historię anulowania i punkty bliskie wygaśnięcia. [Pierwsze logowanie przez Mailpit i zawartość zestawu](docs/database/uruchomienie.md#konto-pokazowe-w-androidzie)

### Scenariusz lokalny bez logowania

1. Na ekranie powitalnym wybierz **Otwórz wersję demonstracyjną**. Na ekranie Start wybierz „Poznaj dietę”, a potem „Wybierz tę dietę”.
2. Pozostaw 2000 kcal i wybierz 31 dni. Cena dzienna wynosi 85 zł, a rabat 15%.
3. Wejdź do kalendarza, włącz pomijanie weekendów i wybierz kolejne dni automatycznie. Możesz wskazać daty ręcznie albo wybrać początek i koniec przedziału. Przedział musi zawierać dokładnie zamówioną liczbę dostępnych dni.
4. Wpisz fikcyjny adres i przejdź do podsumowania. Przed rabatem jest 2635,00 zł, a po rabacie 2239,75 zł.
5. Zapisz konfigurację. Na ekranie Start można wrócić do szkicu, w Kalendarzu obejrzeć daty, a w Profilu zmienić wygląd lub usunąć zapis.

W konfiguratorze demonstracyjnym przyjęto do 365 dostaw i kalendarz na dwa lata naprzód. Ostateczne limity ma zwracać backend. Daty wyznaczane są według strefy Europe/Warsaw, z trzema pełnymi dniami wyprzedzenia.

## Dostawy i zwroty w lokalnym demo

Na ekranie Start otwórz **Moje dostawy** albo wybierz zakładkę **Kalendarz**. Wersja demonstracyjna zawiera jedno przykładowe opłacone zamówienie Leśnej Uczty na 31 dni, po 2000 kcal. Pierwsza dostawa przypada dzień przed pierwszym uruchomieniem tej funkcji. Harmonogram i saldo zachowują się między uruchomieniami. Szkice z konfiguratora nadal są osobną sekcją kalendarza.

1. Kalendarz domyślnie wskazuje pierwszy dzień dostępny do anulowania. Otwórz **Zobacz jadłospis**. Dotknięcie posiłku rozwija skład, alergeny, gramaturę i makroskładniki przykładowej porcji.
2. Wybierz **Zmień dietę** i wskaż tańszą dietę dla tej daty. Dla Dzikiej Klasyki podsumowanie pokaże 55,25 zł i zwrot 17,00 pkt. Po potwierdzeniu sprawdź nowy jadłospis, składniki i saldo.
3. Wybierz **Anuluj dostawę**. W przypadku zmienionego dnia otrzymasz kolejne 55,25 pkt. Anulowanie dnia z pierwotną Leśną Ucztą daje jednorazowo 72,25 pkt.
4. Po potwierdzeniu otwórz **Przejdź do punktów**. Historia wskazuje powód każdego zwrotu, datę dostawy, kwotę, dzień przyznania i termin wygaśnięcia. Wróć do kalendarza, by sprawdzić status tego samego dnia.

Saldo i status wynikają z tego samego lokalnego wpisu. Punkty wygasają w rocznicę przyznania według daty w Warszawie. Dla 29 lutego rocznicą w roku nieprzestępnym jest 28 lutego. Zapis jest demonstracyjny i obejmuje pojedyncze dostawy.

## Płatność za zamówienie

W potwierdzeniu zamówienia z kwotą do dopłaty wybierz **Zapłać w sandboxie**. Po powrocie z przeglądarki aplikacja pobierze stan rozliczenia z FastAPI. Potrzebne są dane sprzedawcy Sandbox i publiczny adres HTTPS dla powiadomień operatora. [Konfiguracja Przelewy24 Sandbox](docs/api/uruchomienie.md#przelewy24-sandbox)

## Płatności w panelu administratora

W **Centrum dowodzenia dzika → Płatności i dopłaty** wybierz dzień lub okres. Lista pokazuje kwotę i stan każdej próby płatności, w tym dopłaty za zmiany dostaw. Przycisk **Szczegóły zamówienia** prowadzi do powiązanego zamówienia. [Zasady zestawienia płatności](docs/api/uruchomienie.md#zestawienie-płatności-administratora)

## Dostawy na wybrany dzień

Na koncie administratora wybierz **Start → Centrum dowodzenia dzika → Dostawy na dzień**. Wskaż datę, aby sprawdzić odbiorców, adresy i instrukcje do dostaw. Rozwiń pozycję, aby zobaczyć posiłki i historię zmian, lub wybierz numer zamówienia, aby przejrzeć całość. [Lista dostaw administratora](docs/api/uruchomienie.md#lista-dostaw-administratora)

## Raport produkcyjny

Na koncie administratora wybierz **Start → Centrum dowodzenia dzika → Raport produkcyjny**. Wskaż dzień dostawy lub przedział dat. Przy każdym posiłku zobaczysz dietę, kaloryczność zestawu, liczbę porcji i ich łączną masę. [Zasady liczenia porcji](docs/api/uruchomienie.md#raport-produkcyjny)

## Zestawienie dla kuchni

Na koncie administratora wybierz **Start → Centrum dowodzenia dzika → Zapotrzebowanie kuchni**. Wskaż datę dostawy lub przedział, aby zobaczyć liczbę zestawów, posiłków i potrzebne składniki. Przycisk **Zapisz pełne zestawienie CSV** obejmuje wszystkie składniki pasujące do wybranych filtrów. [Zasady przeliczania i konfiguracja](docs/api/uruchomienie.md#zapotrzebowanie-kuchni)

## Statystyki cateringu

Na koncie administratora otwórz **Start → Centrum dowodzenia dzika**. Zobaczysz dostawy na dziś i jutro, liczbę aktywnych klientów i zamówień oraz rozliczenia. W sekcji **Sprzedaż i powroty klientów** możesz wybrać okres i porównać liczbę zamówień poszczególnych diet. [Definicje wskaźników](docs/api/uruchomienie.md#statystyki-administratora)

## Zamówienia klientów w panelu administratora

Na ekranie Start administratora wybierz **Zamówienia klientów**, aby wyszukać zamówienie i sprawdzić płatności, terminy, adresy, menu oraz historię zmian. [Filtry i szczegóły zamówienia](docs/api/uruchomienie.md#zamówienia-w-panelu-administratora)

Wybierz **Klienci**, aby wyszukać osobę po nazwisku lub adresie e-mail. W szczegółach znajdziesz zakupy, dostawy, saldo punktów i historię zamówień tej osoby. [Statystyki klienta](docs/api/uruchomienie.md#klienci-w-panelu-administratora)

## Historia zamówień

Worker oznacza opłaconą dostawę jako zrealizowaną po upływie jej dnia w Polsce. Po rozliczeniu ostatniego terminu klient zobaczy zakończone zamówienie w historii. [Zamykanie dostaw](docs/api/uruchomienie.md#zamykanie-dostaw)

W **Start → Historia zamówień → Moje statystyki zakupów** sprawdzisz opłacone i ponowne zamówienia, zaplanowane i zrealizowane dostawy oraz sumę wpłat i dopłat P24 Sandbox. [Zasady liczenia](docs/api/uruchomienie.md#statystyki-własnych-zakupów)

Po zalogowaniu otwórz **Start → Historia zamówień**, aby przejrzeć rozliczenia i wybrać dzień dostawy. **Zamów tę dietę ponownie** otwiera konfigurator nowego zakupu. [Historia zamówień i dostaw](docs/api/uruchomienie.md#historia-zamówień-i-dostaw)

## Zmiana dostawy

Po zalogowaniu otwórz **Szczegóły i zmiany dostawy** w kalendarzu na ekranie Start albo wybierz termin w historii zamówień. Przed potwierdzeniem aplikacja pokaże rozliczoną wartość dnia, zwrot punktów lub dopłatę. [Zmiana pojedynczej dostawy w Androidzie](docs/api/uruchomienie.md#zmiana-pojedynczej-dostawy-w-androidzie)

Aby anulować kilka terminów jednego zamówienia, wybierz **Anuluj wybrane dostawy** w kalendarzu lub szczegółach zamówienia. Zaznacz daty i sprawdź łączny zwrot do Leśnej Skarbonki przed potwierdzeniem. [Anulowanie kilku dostaw](docs/api/uruchomienie.md#anulowanie-kilku-dostaw)

Aby zmienić kilka dostaw, wybierz **Zmień wybrane dostawy**. Ustaw zmianę dla każdego terminu i sprawdź wspólną wycenę. [Zmiana kilku dostaw i wymagana migracja](docs/api/uruchomienie.md#zmiana-kilku-dostaw)

## Leśna skarbonka

Zakładka **Punkty** na koncie klienta pokazuje saldo do wydania, rezerwacje, partie punktów i historię operacji. W widoku **Wygasające** można sprawdzić terminy na najbliższe 7 lub 30 dni. [Leśna skarbonka w Androidzie](docs/api/uruchomienie.md#leśna-skarbonka)

## Przedłużenie diety

Ofertę 10% można otworzyć z wiadomości e-mail, z sekcji **Promocje** na ekranie Start lub ze szczegółów zamówienia w historii. W lokalnym środowisku Mailpit aplikacja przyjmuje również kod z wiadomości. [Uruchomienie rabatu za przedłużenie](docs/api/uruchomienie.md#rabat-za-przedłużenie)

## Dalsza realizacja

Kolejnym krokiem jest przegląd pozostałych wymagań technicznych aplikacji względem specyfikacji. Testy i odbiór całego systemu są osobną fazą.

Pełna specyfikacja znajduje się w `MASTERPROMPTtuim.docx`. Aktualny zakres i wyniki są w `IMPLEMENTATION_STATUS.md`, a kolejność dalszych prac w `IMPLEMENTATION_PLAN.md`. Lokalny konfigurator wymaga jawnego wejścia do demo. Po zalogowaniu katalog i ceny pochodzą z API. Po potwierdzeniu konta klient może zapisać adres w Profilu, wybrać terminy w konfiguratorze i uzyskać wycenę, wykorzystać punkty i potwierdzić zamówienie. [Zakup z punktami w Androidzie](docs/api/uruchomienie.md#zakup-z-punktami-w-androidzie) Weryfikacja nowego adresu wymaga skonfigurowania geokodera. [Adresy i zasięg dostaw](docs/api/uruchomienie.md#adresy-i-zasięg-dostaw)
