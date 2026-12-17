# Stan na 16 grudnia 2026

## Wybór metody w symulatorze płatności, 17 grudnia 2026

Ekran płatności umożliwia wybór karty albo BLIK. Sprawdza w przeglądarce długość i zapis fikcyjnych danych. Pola karty i kodu BLIK nie należą do danych przesyłanych przez formularz. Ekran pokazuje krótką informację o fikcyjnych danych i braku obciążenia. Symulator zachowuje zatwierdzenie, anulowanie, kwotę i powrót do aplikacji. Zmieniono stronę serwera, więc aktualny APK pokazuje nowy formularz bez wymiany pliku instalacyjnego.

## Promień 20 km i sprawdzanie lokalizacji bez numeru budynku, 17 grudnia 2026

Zgodnie ze zmianą użytkownika zmniejszono promień 18 centrów do 20 km. Migracja aktualizuje istniejącą bazę. Nowe zapisy i edycje adresów wyznaczają szacowany punkt na podstawie miejscowości i kodu pocztowego. Ulica i numer budynku nadal są zapisywane dla dostawcy. Poprzednie zamówienia zachowują swoje dane. W odpowiedziach GUS Warszawa 01-476 znalazła się w zasięgu, a Radzieszyn, Sędziszów Małopolski i Suwałki poza zasięgiem. Android pokazuje nowy limit i zaznacza, że odległość jest szacowana.

## Test adresów na fizycznym telefonie, 17 grudnia 2026

GUS zwracał dwa trafienia dla numeru z literą, między innymi numer `20a` i sąsiedni `20`, bez osobnego wyniku `single`. Backend filtruje teraz wszystkie zwrócone punkty po miejscowości, kodzie, ulicy i numerze budynku. Oblicza zasięg, gdy zostaje jedna zgodna lokalizacja. Sprawdzono również drugi zgłoszony przypadek, w którym kod ulicy w formularzu różnił się od kodu w rejestrze GUS.

Dla miejscowości bez ulic GUS obsługuje także formularz z nazwą miejscowości powtórzoną w polu ulicy. Z publicznego API potwierdzono zasięg Radzieszyna, 34,06 km od centrum we Wrocławiu. Zmiana dotyczy geokodowania po stronie serwera.

## Symulator płatności przez HTTPS

Dodano opcjonalny `HOSTED_DEMO_PAYMENTS=1` dla publicznego środowiska pokazowego. Przy skonfigurowanym adresie HTTPS aplikacja otwiera stronę z kwotą, zatwierdzeniem i anulowaniem. Po zamknięciu ekranu pobiera stan z API. Próby są zapisywane jako `DEMO` i korzystają z tych samych reguł zamówienia i dopłaty. Przy ustawieniach konta Przelewy24 tryb zdalnego symulatora nie zostanie aktywowany. Zaliczono 61 testów backendu z PostgreSQL, w tym przypadki powtórnego zatwierdzenia, anulowania i braku rozliczenia przy wyłączonej konfiguracji.

Włączono opcję na istniejącej bezpłatnej usłudze Render i wdrożono commit `c86d59e`. `/health/ready` zwrócił HTTP 200. Na emulatorze z publicznym API sprawdzono płatność testową o wartości 65,00 zł. Po anulowaniu aplikacja zachowała stan oczekujący, a po ponowieniu, zatwierdzeniu i powrocie pokazała potwierdzenie płatności. Neon zapisał kolejno `DEMO/CANCELLED` i `DEMO/VERIFIED`, jedno zdarzenie weryfikacji i zamówienie `ACTIVE`. Przeszło 19 testów JVM Androida. APK debug zbudowano i wgrano na emulatorze. Zbudowano również niepodpisany wariant release.

## Backend online na Renderze i PostgreSQL w Neon

Backend z commita `a26ba24` uruchomiono jako bezpłatny Render Web Service z osobną bazą Neon Free we Frankfurcie. Render oznaczył wdrożenie jako `Live` po korekcie komendy Docker Command. Publiczny endpoint `https://dieta-udzika.onrender.com/health/ready` zwrócił HTTP 200 i `{"status":"ready"}`. `GET /api/v1/diets?limit=2` zwrócił dwie pozycje z katalogu. Zbudowano lokalny APK debug z `-PdietaApiOrigin=https://dieta-udzika.onrender.com` i uruchomiono go na emulatorze Pixel 7. Logowanie na istniejące konto zdalne, SMTP i zdalne płatności pozostają do sprawdzenia.

W rozszerzonej kontroli publiczne API zwróciło 8 diet i warianty każdej z nich. Nieprawidłowy limit katalogu dał HTTP 422, brak sesji przy odczycie profilu i panelu administratora dał HTTP 401. Ponownie zaliczono 59 testów backendu z osobnym PostgreSQL i Mailpit oraz 17 testów JVM Androida.

W Neon utworzono konta pokazowe `student@example.com` i `admin@example.com`. Rejestrację klienta wykonano przez publiczne API, a weryfikację zakończono jednorazowym tokenem testowym przygotowanym w bazie. Ponowne użycie tokena dało HTTP 422. Potwierdzono sesje i rozdzielenie uprawnień, w tym HTTP 403 dla klienta w panelu administratora. GUS potwierdził adres w Warszawie, a aplikacja odczytała po edycji zapisany adres domyślny. Próba zapisu adresu poza zasięgiem i sprawdzenie nieistniejącego budynku zakończyły się właściwą odmową. Android ponawia raz operację adresową po `GEOCODER_BUSY`. APK z poprawką zbudowano i wgrano na emulatorze.

Zdalny zakup za fikcyjne punkty utworzył jedno aktywne zamówienie pomimo powtórzenia potwierdzenia. Po zmianie kaloryczności dostawa zapisała wersję 2, a historię i 1750 kcal odczytano z publicznego API lub w aplikacji na emulatorze. Administrator odczytał zestawienia produkcji i dostaw, zapotrzebowanie składników oraz eksport CSV.

W Render ustawiono `PUBLIC_BASE_URL` i odcisk certyfikatu testowego APK. Publiczne `/.well-known/assetlinks.json` zwróciło HTTP 200 z pasującym pakietem i odciskiem. Po ponownej weryfikacji emulator zgłosił kod 1024 i dla adresu resetu wskazał systemowy wybór aplikacji. Automatyczne otwieranie linku pozostaje otwarte. Wydanie podpisane innym kluczem będzie wymagało jego odcisku. Żądanie resetu hasła zostało przyjęte, a wiadomości testowe pozostają w kolejce. Do wysyłki potrzebne są worker i skonfigurowany nadawca. Render Free blokuje porty wychodzące 25, 465 i 587. Próba zdalnej płatności zakończyła się `503 P24_UNAVAILABLE` bez przekierowania. Do odbioru zewnętrznego potrzebne są dane konta Sandbox. Lokalny symulator jest sprawdzony w regresji.

## Regresja i rzeczywiste adresy GUS

Zaliczono 59 testów backendu z PostgreSQL i Mailpit. Pokrycie wyniosło 83,88%, a audyt 102 par operacja i status HTTP nie wykazał rozbieżności odpowiedzi z OpenAPI. Scenariusze Androida objęły zestaw podstawowy, zmiany grupowe wraz z CSV, przedłużenie, płatność demonstracyjną z książką adresową i strony linków pocztowych. [Wyniki i polecenia](docs/testy.md)

Dodano integrację z GUS i włączono ją w lokalnym Compose. Kontener zweryfikował dwa publiczne adresy i odrzucił błędny kod pocztowy. Dla budynku w Warszawie obliczono 0,42 km do najbliższego regionu. Dla urzędu w Suwałkach obliczono 108,48 km do Białegostoku, więc dostawa jest niedostępna. Na emulatorze zapisano poprawny adres, ustawiono go jako domyślny i potwierdzono wybór przy zakupie po ręcznym wskazaniu dostawy z następnego miesiąca. Zakres obejmował także nieistniejący numer budynku oraz zachowanie zaznaczenia między miesiącami. [Konfiguracja](docs/api/uruchomienie.md#adresy-i-zasięg-dostaw) · [Raport testu](reports/regresja-gus-final/index.html)

Powtórzono oba motywy przy tekście 150% oraz test dostępu do lokalnego API po bezczynności. Zaliczono 17 testów JVM, zbudowano APK debug i niepodpisany release. Lint zgłosił 0 błędów i 32 ostrzeżenia. Publiczne wdrożenie wymaga dostępu do hostingu oraz konfiguracji usług zewnętrznych. [Raport odbioru](docs/raport-koncowy.md)

## Edycja adresu w działającym pokazie

Lokalne API bez ustawionego Nominatim zwracało błąd niedostępności przy edycji adresu. Włączono opcjonalną obsługę kilku fikcyjnych adresów pokazowych z zapisanymi współrzędnymi. Na działającym Compose sprawdzono adres Kuby 1, 00-001 Warszawa bez zapisywania go na koncie. Zaliczono 58 testów backendu, w tym zapis edycji w osobnej bazie, odmowę dla nieznanego budynku i granicę zasięgu. Nowe APK przy nieznanym adresie pokazuje przykłady obsługiwane w tym trybie. Testy JVM i kompilacja APK debug zakończyły się poprawnie. [Przykłady adresów](docs/api/uruchomienie.md#adresy-i-zasięg-dostaw)

## Połączenia po bezczynności i opisy płatności

Na emulatorze z backendem Compose odtworzono błąd `unexpected end of stream` po ośmiu sekundach bezczynności. Lokalny klient otwiera teraz nowe połączenie zamiast pobierać z puli gniazdo zamknięte przez API. Test przed zmianą zakończył się błędem, a po zmianie zaliczył trzy odczyty bez ręcznego ponowienia. [Instrukcja testu](docs/testy.md)

Podsumowanie zamówienia i przycisk przejścia do płatności mają krótsze opisy. Lokalna strona potwierdzenia nadal informuje o symulacji i braku obciążenia. Po zmianie powtórzono pełny zakup testowy w Androidzie i potwierdzono aktywację zamówienia oraz zapis `DEMO/VERIFIED` w PostgreSQL. [Scenariusz pokazu](docs/prezentacja.md#lokalna-symulacja-płatności)

## Czarny ekran na emulatorze Pixel 7

Na Pixelu 7 API 37.2 odtworzono czarny ekran przy zimnym starcie z domyślną grafiką emulatora. Android widział elementy ekranu powitalnego i proces aplikacji działał. Zapisano programowe renderowanie SwiftShader i zimny start w lokalnym profilu tego Pixela. Android Studio uruchomiło urządzenie w panelu Running Devices, log emulatora potwierdził SwiftShader, a kliknięcie Run wyświetliło ekran powitalny w tym panelu. Pakiety `com.example.cookbook` i `com.example.cookbook.cloud` pozostały zainstalowane.

## Lokalny odbiór linków z Mailpit

Na emulatorze Androida 17 otwarto cztery linki z wiadomości Mailpit w WebView. Zweryfikowano aktywację konta, reset hasła i odmowę ponownego użycia obu linków. FastAPI przyjęło nowe hasło i odrzuciło poprzednie. Strony zmiany adresu e-mail i przedłużenia diety pokazały kody odpowiadające wiadomościom. Test `DIETA_MAIL_LINKS=1` używa jednorazowego PostgreSQL i Mailpit. Automatyczne otwieranie aplikacji przez Android App Links na publicznym HTTPS pozostaje do odbioru zewnętrznego. [Instrukcja testu](docs/testy.md)

## Lokalny odbiór adresów dostawy

Na emulatorze Androida 17 klient zapisał fikcyjny adres w Warszawie, pokazał blokadę zapisu dla współrzędnych ponad 50 km od najbliższego regionu i wyświetlił komunikat po HTTP 503 z geokodera. W jednorazowej bazie PostgreSQL potwierdzono, że zapisano tylko adres w zasięgu. Odbiór korzystał z lokalnego serwera HTTP o formacie Nominatim i można go powtórzyć przez `DIETA_ADDRESSES=1`. Zewnętrzny geokoder z danymi Polski wymaga osobnego odbioru. [Instrukcja testu](docs/testy.md)

## Lokalna płatność demonstracyjna

Dodano lokalną stronę potwierdzenia lub anulowania próby. APK debug otwiera ją w osobnym oknie i odczytuje aktualny stan po powrocie. Backend używa istniejącego rozliczenia zamówień i oznacza te płatności jako `DEMO`. Tryb jest włączony na stanowisku pokazowym przez `LOCAL_DEMO_PAYMENTS=1` przy lokalnym adresie API i Mailpit.

Zaliczono 57 testów backendu na PostgreSQL i Mailpit. Sprawdzono zakup, dopłatę, anulowanie, ponowienie i pojedynczy zapis potwierdzenia. Audyt 98 par operacja i status HTTP nie wykazał rozbieżności z OpenAPI. [Scenariusz pokazu](docs/prezentacja.md#lokalna-symulacja-płatności)

Na emulatorze Androida 17 potwierdzono płatność testową 49,00 zł i powrót do aktywnego zamówienia. W osobnej bazie odbiorowej sprawdzono zamówienie `ACTIVE` i jeden zapis płatności `DEMO` w stanie `VERIFIED`. [Instrukcja powtórzenia](docs/testy.md)

# Stan na nowym stanowisku — 15 grudnia 2026

## Pierwsze uruchomienie lokalne

Źródła z pakietu przekazania zapisano w lokalnym Git jako `f819696`. Doinstalowano Python 3.12.10 i przygotowano środowisko `.venv` z zależnościami testowymi. Wygenerowano lokalny `.env` z nowymi sekretami i wskazano istniejący SDK Androida w ignorowanym `mobile/local.properties`. Na Windows dostępne są JBR 25.0.3, SDK 37.0, Build Tools 36.0.0 i obrazy emulatora Android 17. Docker Desktop uruchomił silnik 29.9.2 z Compose 5.6.1.

Na nowych woluminach uruchomiono PostgreSQL 17.12, FastAPI, workera i Mailpit. Usługa `init` zakończyła się kodem 0, wszystkie usługi długotrwałe osiągnęły stan healthy, a API zwróciło `{"status":"ready"}`. PostgreSQL potwierdził rewizję `0011_kitchen_units`, osiem diet i 200 posiłków. Zaimportowano fikcyjne dane prezentacji i utworzono lokalnego administratora `odbior-admin@dietaudzika.test`. Na tych samych danych z raportu kuchni porównano 23 pozycje w SQL, JSON i CSV, a globalne statystyki wskazały sześć opłaconych zamówień i cztery ponowione zakupy.

## Zmiany grupowe w Androidzie

Podczas odświeżania listy wybrane dostawy zachowują identyfikatory i wersje. Gdy wersja albo dostępność się zmienia, klient wymaga usunięcia nieaktualnych pozycji przed nową wyceną. Odbiór anulowania może ponowić potwierdzenie pod tym samym kluczem bez pobierania listy dostaw. Nowa odpowiedź zawiera terminy, a starsze zapisane wyniki nadal dają się odczytać. Powrót do zamówienia z oczekującej dopłaty zachowuje lokalny identyfikator potwierdzenia, dzięki czemu można wznowić płatność w szczegółach zamówienia.

## Testy i ograniczenia

Zaliczono 55 testów backendu z PostgreSQL i Mailpit, 17 testów JVM i 6 testów podstawowego zestawu Androida na emulatorze. Pokrycie Pythona wyniosło 83,53%. Porównano 98 zaobserwowanych par operacja i status HTTP z kontraktem OpenAPI. Zbudowano APK debug i niepodpisany release. Lint zakończył się z 0 błędów i 31 ostrzeżeniami. Osobny scenariusz zmian grupowych przeszedł przy tekście 150% w obu motywach. W motywie nocnym dodatkowo sprawdzono ponowny zakup z bieżącą wyceną 680,00 zł, historię anulowania w portfelu i daty ważności punktów. Uzupełniono [raport testów](docs/testy.md) i dodano walidację kontraktu do konfiguracji CI.

W oddzielnym przebiegu systemowy selektor dokumentów zapisał CSV w lokalnym katalogu Pobrane emulatora. Test odczytał nagłówek i dane z tego pliku. Na ekranie 320 dp przy tekście 150% filtry portfela przechodzą teraz do kolejnego wiersza. Scenariusz grupowy i przełączanie portfela przeszły po poprawce. Po odbiorze przywrócono ustawienia emulatora, zainstalowano aktualny debug APK i ponownie potwierdzono `/health/ready` w Compose.

Pełny odbiór zewnętrzny pozostaje otwarty dla zdalnego GitHub Actions i Render, konta Przelewy24 Sandbox z publicznym callbackiem, własnego geokodera, zewnętrznego SMTP oraz linków zweryfikowanych z publicznej domeny. [Raport dla prowadzącego](docs/raport-koncowy.md) podaje wyniki, instrukcje i wymagane dostępy.

# Stan na 15 grudnia 2026 przed przeniesieniem

## Przeniesienie na drugi komputer

Dodano [instrukcję pierwszego uruchomienia](START_TUTAJ.md) i [zależności lokalne](requirements-dev.txt). Uściślono wymagania JDK 25 dla procesu Gradle i Java 17 dla kodu aplikacji. W próbnie rozpakowanym archiwum sprawdzono generowanie i zachowanie lokalnego pliku środowiska, konfigurację Compose, załadowanie modułów API i workera oraz zgodność wersji lokalnych pakietów z listą wymagań. Walidator potwierdził 69 operacji OpenAPI i 17 kroków przykładu. Pytest wykrył 49 testów backendu w trybie zbierania przypadków. Kontrole wykonano na dotychczasowym komputerze z już zainstalowanymi narzędziami. Nie wykonano czystej instalacji, uruchomienia kontenerów ani kompilacji na docelowym komputerze.

## Przegląd przed przekazaniem projektu

Przygotowano [instrukcję dla kolejnego konta Codex](PRZEKAZANIE_CODEX.md). Lokalny Git nie zawierał commitów ani zdalnego repozytorium. Przejrzano specyfikację, tabelę 98 kryteriów, wybrane źródła i zapisane raporty. Statyczne porównanie wykazało zgodność 69 par metoda HTTP i ścieżka w FastAPI i OpenAPI. Pełne porównanie odpowiedzi pozostaje otwarte.

Nie zmieniano kodu aplikacji i nie powtarzano testów. Wyniki 68 testów podstawowych i pokrycie 76,38% pochodzą z wcześniejszych przebiegów lokalnych. W raportach JVM 11 przypadków dotyczy demo, a 2 klienta z API. Kolejny etap obejmuje przegląd zmian grupowych, dopłat i odzyskiwania stanu, następnie uzupełnienie testów, odbiór wizualny, integracje zewnętrzne i prezentację.

# Stan na 13 grudnia 2026

## Zmiana dostawy i zakup z przedłużeniem

**Implementacja.** Formularz przedłużenia wyjaśnia, kiedy kod jest niekompletny. Szczegóły dostawy i wyceny zmian używają polskiego zapisu liczby kalorii. Po obliczeniu ceny pole liczby dni zwalnia fokus i klawiatura znika. Wariant odbioru `DIETA_RENEWAL=1` pobiera kod z jednorazowej skrzynki Mailpit i sprawdza skutki zakupu w PostgreSQL.

**Wynik w obu motywach przy czcionce 150%.** Zmiana dzisiejszej dostawy była zablokowana. W przyszłej dostawie zmiana z 2000 na 1500 kcal obniżyła wartość dnia z 85,00 do 77,00 zł. Sprawdzono historię, wersję 2 zmienionego dnia i zwrot 8,00 pkt. Test wpisał kod z Mailpit do formularza. Zakup z rabatem 10% kosztował 44,10 pkt i 0,00 zł. Aplikacja i baza pokazały saldo 83,90 pkt. W bazie sprawdzono powiązanie wykorzystanej promocji z zamówieniem ACTIVE. Ponowne użycie kodu zostało odrzucone. Otwarcie linku HTTPS z aplikacji pocztowej wymaga osobnego sprawdzenia. [Zrzuty](docs/ui/zmiana-przedluzenie.png)

Podczas równoległej kompilacji jeden przebieg przekroczył 20 s oczekiwania na przycisk potwierdzenia po przeliczeniu wyceny. Po zakończeniu kompilacji obie próby na osobnych bazach przeszły. SHA-256 badanego APK debug to `f70f54b71c15a9dad2e245a9180ef9e5a51ab4507885bba5025fcab7affb3605`.

## Formularze na wąskim ekranie

**Implementacja.** Przy niepoprawnym adresie e-mail w rejestracji i odzyskiwaniu konta pole wskazuje błąd. Wycena podaje dozwolony zakres od 1 do 365 dni. Błąd logowania pojawia się pod hasłem, a po rozpoczęciu korekty znika. W podsumowaniu zakupów limit punktów jest opisany przy polu. Przyciski „Bez punktów” i „Użyj maksimum” przechodzą do osobnych wierszy, kiedy brakuje miejsca.

**Sprawdzone w działającej aplikacji.** Na Androidzie 17 przy szerokości 320 dp i czcionce 150% sprawdzono odrzucenie niewłaściwych danych i możliwość korekty. Po błędnym haśle klient zalogował się poprawnie. Serwer przyjął prośbę o odzyskanie konta. Po zmianie 366 dni na jeden i zastąpieniu 999 punktów dopuszczalnymi 49,00 pkt zamówienie zostało zapisane w PostgreSQL jako ACTIVE z kwotą 0,00 zł. Sprawdzono także korektę powtórzonego hasła w rejestracji. [Zrzuty z obu motywów](docs/ui/formularze-320dp.png)

**Nawigacja i regresja.** Przy zwiększonej czcionce zakładka „Zamówienia” administratora dostaje więcej miejsca. Do testu dodano odczyt liczby wierszy każdej z czterech etykiet. W obu motywach każda zajmuje pojedynczy wiersz. Po zmianach zaliczono 68 testów podstawowego zestawu (49 backendu, 13 JVM i 6 na emulatorze) oraz dwa dodatkowe przebiegi na małym ekranie. Android Lint uruchomiony offline podał 0 błędów i 35 ostrzeżeń. Zbudowano niepodpisany APK release.

# Stan na 12 grudnia 2026

## Odbiór wizualny Androida przy tekście 150%

**Poprawki.** Przy zwiększonej czcionce zakładka kalendarza wyświetla „Daty” i zachowuje opis „Kalendarz” dla czytnika ekranu. Wiersze portfela, statystyk i podsumowania zakupu oddają więcej miejsca długim etykietom, a zakładki portfela można przewijać. Poprawiono odmianę „Cena za 1 dzień”. Kolor ikon systemowych podąża za motywem wybranym w aplikacji.

**Sprawdzone na emulatorze.** Obejrzano po sześć ekranów w motywie dziennym i nocnym na Medium Phone z Androidem 17. W obu wariantach widać wszystkie etykiety nawigacji, daty niedostępne i wybrany dzień oraz podsumowanie z przyciskiem „Zamawiam za punkty”. W motywie nocnym zegar i ikony stanu są jasne. Każdy przebieg zakończył się jednym zamówieniem ACTIVE za 49,00 pkt i 0,00 zł w osobnej bazie PostgreSQL. [Plansze z odbioru](docs/ui/interfejs.md#odbiór-przy-tekście-150)

**Regresja po poprawkach.** Zaliczono 49 testów backendu z PostgreSQL i Mailpit, 13 testów JVM i 6 testów urządzeniowych przy zwykłej wielkości tekstu. Dwa dodatkowe przebiegi przy 150% powtarzają ten sam scenariusz zakupu na odrębnych bazach. Android Lint podał 0 błędów i 42 ostrzeżenia, a Gradle zbudował niepodpisany APK release. SHA-256 aktualnego APK debug to `65127e205c63f489ea4060e6e38dfb12f2da2e879f2e573893d2db0785f6b3d3`.

## Wcześniejszy odbiór lokalny backendu i Androida

**Wynik końcowy.** 68 testów zaliczonych, 0 błędów, 0 pominiętych. Backend przeszedł 49 testów na Pythonie 3.12.14 z jednorazowymi PostgreSQL 17 i Mailpit, w tym migracje w obu kierunkach. Na JVM zaliczono 13 przypadków, w tym testy transportu HTTP i odczytu historii finalnego klienta. Na emulatorze Medium Phone z Androidem 17 przeszło 6 testów urządzeniowych. Pytest wykonał 2926 z 3831 mierzonych wierszy Pythona (76,38%). [Raporty i powtórzenie przebiegu](docs/testy.md)

**Sprawdzone w działającym systemie.** Klient zalogował się, otworzył historię i portfel, wybrał dietę, datę i adres, a następnie potwierdził zakup za punkty. Po teście sprawdzono w PostgreSQL status ACTIVE, 4900 setnych punktu i 0 groszy do zapłaty. Scenariusz urządzeniowy potwierdził również wybór obu motywów, wylogowanie, logowanie administratora i odczyt raportu kuchni oraz list klientów i zamówień. W osobnych integracjach backendu sprawdzono aktywację i odzyskanie konta z wiadomości Mailpit, zmiany diety, kalorii, porcji i adresu, rozliczenia pojedyncze i grupowe, anonimizację adresów w historii, wygaśnięcie punktów i promocji. Raport kuchni i eksport CSV podały 110 g oraz 3 sztuki jaj dla dwóch porcji po 55 g i jednej anulowanej dostawy.

**Poprawki i kontrole techniczne.** Dodano obsługę uprawnienia do lokalnej sieci dla serwera debug na Androidzie 17. Test urządzeniowy przyznawał uprawnienie automatycznie. Poprawiono deklarację domeny w konfiguracji debug oraz zaktualizowano asercje dla aktualnego API. Zbudowano APK debug i niepodpisany release oraz lokalny obraz backendu. Android Lint zgłosił 0 błędów i 42 ostrzeżenia. Sprawdzono Ruff, kompilację Pythona, 69 operacji kontraktu OpenAPI i 17 kroków przykładu rozliczeń. Dwa wywołania workera zakończyły się poprawnie. SHA-256 badanego APK debug to `7b0f50b73bf8f71eec0c58a4390a22dcc93169554243787f84b8ae2c0e161b15`.

**Granice odbioru.** Geokoder i operator płatności miały kontrolowane odpowiedzi testowe. Spóźniona dopłata trafiła do wyjaśnienia, bez zmiany dostawy. Wymagają potwierdzenia połączenia z docelowym geokoderem, transakcja u operatora P24 Sandbox, zdalny GitHub Actions, Render oraz pełny odbiór wizualny i prezentacja. [Zakres każdego kryterium](docs/kryteria-akceptacji.md)

# Stan na 11 grudnia 2026

## Historia zmian posiłków i adresów oraz przegląd kryteriów odbioru

**Implementacja.** Klient i administrator w szczegółach dostawy widzą nazwę usuniętej lub przywróconej porcji. Android porównuje zapisane wersje po identyfikatorze porcji. Dla zmiany adresu API udostępnia poprzedni i nowy adres z wpisu historii, o ile zachowały się po anonimizacji. Widok pokazuje także zapisane wskazówki dla dostawcy. Starsze wpisy bez odpowiednich pól nadal pokazują rodzaj i datę operacji.

**Przegląd wymagań.** [Tabela odbioru](docs/kryteria-akceptacji.md) obejmuje wszystkie 98 kryteriów rozdziału 44. Każde ma odnośnik do źródeł i czynność do wykonania podczas odbioru. Przegląd objął m.in. raport składników, eksport CSV i statystyki administratora. Testy finalnego klienta wymagają rozszerzenia poza istniejące przypadki demonstracji.

**Sprawdzenia techniczne.** Kompilacja APK debug offline zakończyła się powodzeniem w 24 s. Ruff, kompilacja zmienionego modułu Pythona i walidacja OpenAPI zakończyły się poprawnie. W fazie testów sprawdzić w PostgreSQL i na emulatorze zmianę adresu z różnymi instrukcjami, anonimizację, wpis bez zapisanych porcji oraz usunięcie i przywrócenie porcji w pojedynczej i grupowej zmianie. Integracje P24 Sandbox, wdrożenie i pipeline mają osobne kroki odbioru.

## Przedłużenie diety i statystyki sprzedaży

**Dodany kod.** Po sprawdzeniu linku na koncie właściciela backend zwraca najwcześniejszą datę dostawy według reguły trzech pełnych dni oraz ostatnią datę zaplanowanej lub zrealizowanej dostawy zamówienia źródłowego, gdy taka dostawa istnieje. Android pokazuje najwcześniejszy termin, a w razie przerwy również datę ostatniej dostawy. W podsumowaniu zakupu podaje nazwę rabatu wybranego przez backend.

Administrator widzi w statystykach zbiorczych i dla wybranego okresu liczbę opłaconych przedłużeń z linku, liczbę zakupów z faktycznie zastosowanym rabatem za przedłużenie oraz łączną wartość rozliczonych wpłat. Przegląd kodu objął przygotowanie wiadomości, walidację po zalogowaniu, przekazanie potwierdzenia źródła do wyceny, rezerwację promocji, rozliczenie i zliczanie zamówień według daty opłacenia.

**Sprawdzenia techniczne.** Dwie kompilacje APK debug offline zakończyły się powodzeniem w 56 s i 23 s. W pierwszej pojawiło się ostrzeżenie o wersjach XML narzędzi Android SDK. Ruff, kompilacja zmienionych modułów Pythona i walidacja OpenAPI zakończyły się poprawnie. W fazie odbioru sprawdzić przejście z e-maila przez logowanie i płatność sandbox do statystyk, w tym anulowaną ostatnią dostawę, wejście po terminie zapewniającym ciągłość, rabat ilościowy równy promocji lub wyższy oraz próbę użycia oferty na innym koncie.

## Ponowienie wyceny i dopłaty za zmianę dostaw

**Implementacja.** Po anulowaniu oczekującej próby płatności lub jednoznacznym odrzuceniu rejestracji przez P24 Sandbox backend zwalnia rezerwację punktów w transakcji zapisującej wynik próby. Dotyczy zakupu i dopłaty. Kolejna próba sprawdza istniejącą rezerwację i w razie potrzeby rezerwuje dostępne partie w kolejności FEFO pod blokadą portfela. Ponowienie z tym samym kluczem odczytuje poprzedni wynik. Najwcześniejsza data ważności wybranych punktów ogranicza termin rozliczenia.

Android umożliwia ponowienie przerwanego odczytu wyceny z tym samym wyborem dostaw i punktów. Przed wyświetleniem wyceny pojedynczej zmiany porównuje identyfikator dnia, wersję i rodzaj operacji z wysłanym żądaniem. Przy dopłacie umożliwia korektę punktów po zmianie salda. Po upływie terminu pojedynczej lub grupowej dopłaty kieruje do odczytu stanu zmiany. Serwer rozstrzyga o zastosowaniu modyfikacji.

**Sprawdzenia techniczne.** Dwa przebiegi `:app:assembleDebug --offline` zakończyły się powodzeniem w 15 s i 11 s. Ruff i kompilacja zmienionego modułu Pythona zakończyły się poprawnie. Do fazy testów odłożono rozliczenia na PostgreSQL i P24 Sandbox, w tym ponowienie po utracie odpowiedzi, równoległe operacje na saldzie, zwolnienie rezerwacji i spóźnione powiadomienie operatora po anulowaniu pierwszej próby.

## Zakup, rabaty i punkty (rozdziały 15, 16, 19, 22–24 i 30)

**Zaimplementowano.** Po wybraniu diety, wariantu i liczby dni klient wybiera terminy, następnie adres, a potem pobiera wycenę. Można wrócić z podsumowania do adresu lub dat. Przy tej samej konfiguracji diety kalendarz zachowuje wybór po powrocie z poprzedniego kroku lub książki adresowej. Zmiana adresu wymaga nowej wyceny. Sam wybór dat nie wymaga posiadania adresu.

Panel klienta pokazuje przedziały rabatów ilościowych z aktualnej polityki cenowej. Wstępna wycena wskazuje liczbę dodatkowych dni i wysokość kolejnego korzystniejszego rabatu. Uwzględnia już zastosowaną promocję oraz skonfigurowany limit dni. Na podsumowaniu backend podaje łączne oszczędności, a w portfelu wartość dostępnych punktów w groszach. Zaktualizowano [kontrakt API](docs/api/kontrakt.md), OpenAPI i przykłady odpowiedzi. Nowy APK wymaga backendu z opisanymi polami.

**Przegląd kodu.** W `orders.py` wybór partii punktów uwzględnia rezerwacje i datę wygaśnięcia, a kolejność wyznaczają termin ważności i czas przyznania. W `change_settlement.py` zwrot odtwarza źródła finansowania porcji. W `kitchen.py` raport i CSV pobierają gramatury z zapisanych składników opłaconych dostaw, pomijając dni anulowane i posiłki wyłączone. Nie wykonywano tych operacji na bazie.

**Sprawdzenia techniczne.** Trzy kompilacje Androida offline zakończyły się powodzeniem (1 min 20 s, 21 s, 12 s). Pierwsza zgłosiła ostrzeżenie o wersji XML narzędzi Android SDK. Ruff, kompilacja zmienionych modułów Pythona i statyczna walidacja OpenAPI zakończyły się poprawnie. Nie uruchamiano emulatora, testów, płatności ani wdrożenia. Do późniejszego odbioru zaplanować zmianę adresu po wyborze terminów, powroty w kreatorze, przekroczenie progu z ofertą za przedłużenie oraz porównanie zwrotu i raportu kuchni przed zmianą dostawy i po niej.

# Stan na 10 grudnia 2026

## Przegląd wymagań — pakiety Androida, sesja i katalog

**Dodany kod (rozdziały 3, 33 i 44).** Rozdzielono ekrany Compose i motywy, dane sesji, zapis potwierdzeń, modele profilu, adresy i dane panelu startowego. Lokalne dane i symulacja zamówień mają osobny pakiet `demo`. Zaktualizowano importy istniejących źródeł testowych bez zmiany scenariuszy. Szczegóły opisuje [architektura](docs/architektura.md).

Dodano informację o wygaśnięciu sesji na ekranie logowania. Błędy połączenia, limitu czasu, dostępu, odczytu odpowiedzi i serwera mają odrębne komunikaty po polsku. Zwykłe wylogowanie, usunięcie konta i zmiana hasła nie ustawiają informacji o wygaśnięciu.

**Przegląd źródeł.** W [katalogu](backend/catalog.py) zdefiniowano osiem diet, siedem kaloryczności od 1000 do 2500 kcal co 250 kcal, pięć posiłków oraz cykl 28 dni. Połączenie 40 receptur z dodatkami według grup w plikach CSV daje 200 różnych nazw posiłków. Do odbioru pozostaje sprawdzenie liczby zaimportowanych rekordów, składu, gramatur, alergenów i kaloryczności w PostgreSQL. Przejrzano deklaracje zależności w Gradle i wymagania backendu. Biblioteki MockK, MockWebServer i Testcontainers pozostają w planie fazy testów.

**Budowanie.** Oba przebiegi `:app:assembleDebug --offline` powiodły się. Przebudowa po przeniesieniu pakietów trwała 1 min 15 s, a po zmianie obsługi sesji 36 s. Sprawdzono odnośniki do kodu Kotlin w README i dokumentacji. Nie uruchamiano testów, emulatora ani usług zewnętrznych. Podczas odbioru wymusić odrzucenie odnowienia, sprawdzić powrót do logowania i ponowne wejście na konto. Osobno sprawdzić utratę sieci bez utraty sesji i dobrowolne wylogowanie. Przegląd całej specyfikacji pozostaje otwarty.

## Android — nawigacja główna i modele danych

**Zaimplementowano.** Główny graf Navigation Compose rozdziela trasy gościa, trybu demo, klienta i administratora. Po zmianie sesji oraz przy otwieraniu oferty przedłużenia aplikacja czeka na gotowość grafu. Trasy powrotne uwzględniają miejsce otwarcia szczegółów dostawy lub zamówienia. Pasek zakładek znika podczas rejestracji, logowania i zakupu.

Ekrany historii, porcji, zmian pojedynczych i grupowych, wycen, zamówień, płatności i raportów kuchni otrzymują modele Kotlin. Warstwa danych przetwarza odpowiedzi API i przygotowuje żądania, w tym zapis adresu i zmian dostaw. Kwoty oraz warunki zmian pochodzą z serwera. Lokalny zapis szkicu i dostaw demonstracyjnych pozostaje oddzielny.

**Budowanie.** Trzy przebiegi `:app:assembleDebug --offline` zakończyły się powodzeniem w 37 s, 1 min 23 s i 27 s. W trakcie prac wystąpiło ostrzeżenie o wersji XML narzędzi SDK. Ostatni przebieg wygenerował `mobile/app/build/outputs/apk/debug/app-debug.apk`.

**Do weryfikacji.** Nie uruchamiano emulatora, testów ani transakcji sandbox. Po zakończeniu implementacji sprawdzić przywracanie ekranu po zmianie konfiguracji, wejście z linku przed i po logowaniu, zmianę konta, powrót z płatności i przejścia między listami a szczegółami. Przed fazą testów pozostaje porównanie kodu z pełną specyfikacją i uzupełnienie wykrytych braków.

## Android — formularze, adresy i obsługa administratora

**Zaimplementowano.** Dodano `ProfileViewModel`, `AddressViewModel`, `AdminViewModel` i repozytoria profilu oraz administracji. Obejmują rejestrację, aktywację, reset i zmianę hasła, zmianę e-maila, usuwanie konta, sprawdzanie zasięgu i edycję książki adresowej. Hasła i kody z formularzy nie trafiają do zapisywanego stanu. Operacje na zalogowanym koncie sprawdzają identyfikator sesji pod blokadą przed wykonaniem żądania.

Listy klientów, zamówień, dostaw, wpłat i produkcji korzystają ze wspólnego stronicowania. Dodano odczyt raportów przez repozytorium i eksport CSV z kontrolą sesji. Na liście płatności i w szczegółach zamówienia administrator może sprawdzić zwrot wpłaty P24 Sandbox w stanie `REVIEW`. Operacja wymaga potwierdzenia w oknie i odświeża dane po zgodnej odpowiedzi serwera. Nie zleca zwrotu środków.

Wstępna wycena i oferta przedłużenia korzystają z `CheckoutViewModel`. Usunięto `readApi`, `ApiSection` i `PagedEntries`. Część ekranów nadal korzysta z pól JSON. W głównej nawigacji pozostaje `Page`.

**Budowanie.** Trzy kompilacje `:app:assembleDebug --offline` zakończyły się powodzeniem. Pierwsza zgłosiła ostrzeżenia o wersji XML narzędzi SDK i miejscu zastosowania adnotacji Kotlin. Doprecyzowano adnotację. Ostatni przebieg zakończył się w 20 s. Nie uruchamiano emulatora, testów ani operacji P24. W fazie odbioru sprawdzić zmianę sesji w trakcie edycji i eksportu, obrót ekranu, linki konta, paginację oraz potwierdzony i niepotwierdzony zwrot sandbox.

## Android — zakup, dostawy i rozliczenia sandbox

**Zaimplementowano.** Dodano repozytoria zakupu i rozliczeń oraz cztery ViewModele dla konfiguracji zakupu, wycen zmian, potwierdzeń i płatności. Obejmują odczyt adresów i dostępności, generowanie i sprawdzanie dat, ponowne przeliczenie ceny z punktami, szczegóły dostawy, zmiany pojedyncze i grupowe, anulowania, potwierdzenie zakupu i podgląd rozliczenia. Dane o cenach, terminach i statusie płatności pochodzą z API. Oczekującą płatność można ponownie sprawdzić po błędzie odczytu.

**Wznawianie.** Przy zmianie pojedynczej dostawy zapis rodzaju operacji i identyfikatora wyceny poprzedza wysłanie potwierdzenia. Przy ponownym wejściu w szczegóły tego dnia aplikacja używa tego samego klucza. Dla grupy dni porównuje identyfikatory i wersje dostaw z odpowiedzią serwera. Po błędzie przeliczenia wycofuje wcześniejszy podgląd zmiany. Porównano ścieżki i klucze z kodem FastAPI.

**Budowanie.** Trzy przebiegi `:app:assembleDebug` zakończyły się powodzeniem. Po odmowie dostępu do pliku blokady Gradle i przejściowym limicie kontroli uprawnień końcowa kompilacja `--offline --no-daemon` zakończyła się w 1 min 16 s. Pozostało ostrzeżenie o wersjach XML narzędzi SDK. Nie uruchamiano aplikacji, testów ani transakcji sandbox.

**Pozostaje.** Następne prace obejmują formularze konta, edycję książki adresowej, administrację i główną nawigację. Część widoków nadal czyta pola JSON. W fazie odbioru sprawdzić przerwanie połączenia po wysłaniu potwierdzenia, wznowienie po zamknięciu aplikacji, zmianę konta, wygasłe wyceny i powrót z przeglądarki.

## Android — konto, historia zamówień i portfel

**Zaimplementowano.** `AccountViewModel` i `AccountRepository` obsługują logowanie, wylogowanie, profil, ponowną wysyłkę linku aktywacyjnego, panele klienta i administratora, sprzedaż w okresie, kalendarz, podgląd posiłków, oczekujące zamówienia i saldo. `HistoryViewModel` i `HistoryRepository` obsługują historię i szczegóły zamówienia, listę jego dostaw, statystyki zakupów, partie punktów, terminy wygaśnięcia i historię operacji. Dane tych list są mapowane na modele Kotlin przed wyświetleniem. Stronicowanie ignoruje powtórzone kursory.

Każde logowanie tworzy nowy identyfikator w pamięci. Odnowienie tokenu go zachowuje. Zmiana sesji odtwarza drzewo ekranów, anuluje poprzednie odczyty ViewModeli i usuwa ich wyniki. Repozytoria sprawdzają sesję przed odczytem, a ViewModele ponownie przed publikacją. Powrót do kalendarza wymusza odczyt dostaw z zachowaniem wyboru daty, jeśli jest nadal dostępna.

**Budowanie.** Dwa przebiegi `:app:assembleDebug --offline` zakończyły się powodzeniem. W pierwszym narzędzia SDK zgłosiły ostrzeżenie o wersji XML 4 przy obsłudze do 3. Nie uruchamiano emulatora ani testów. W fazie odbioru sprawdzić m.in. zmianę konta podczas odczytu, obrót ekranu, powrót z edycji dostawy, filtrowanie i zmianę stron.

**Dalsza implementacja.** Szczegóły dnia i zmiany dostawy, zakup, rozliczenia, formularze konta, pozostałe widoki administracyjne oraz nawigacja główna nadal wymagają pracy nad architekturą.

## Warstwa sieciowa i katalog diet (rozdziały 3 i 33)

**Zaimplementowano.** Android korzysta ze wspólnej konfiguracji Retrofit i OkHttp oraz wstrzykiwania zależności przez Hilt. Rejestracja i sesja używają tego samego transportu. Lista diet i szczegóły mają własne ViewModele, StateFlow, repozytorium z modelami Moshi oraz nawigację Navigation Compose. Wyszukiwanie zachowuje wpisany tekst. Dodano obsługę ponowienia odczytu i ładowanie ilustracji przez Coil z lokalną kopią zapasową. FastAPI korzysta z HTTPX i Pydantic Settings w integracjach geokodowania oraz Przelewy24 Sandbox.

**Sprawdzono podczas budowania.** Gradle zakończył `:app:compileDebugKotlin` i `:app:assembleDebug` pomyślnie, także przy ponownym zbudowaniu APK offline. Ruff, kompilacja modułów Pythona i import API zakończyły się poprawnie. Po uruchomieniu Docker Desktop zbudowano obraz `dieta-udzika-backend:local` poleceniem `docker compose build init`. Kontrola zależności `pip check` w obrazie przeszła pomyślnie.

**Zakres weryfikacji.** W tym kroku nie uruchamiano APK, usług Compose ani testów. Nie wysyłano żądań do geokodera ani do P24. Działanie całego przepływu wymaga weryfikacji w fazie testów.

## 9 grudnia 2026

## Android — nawigacja, kalendarze i szczegóły posiłków

Po przeglądzie rozdziałów 7–8 i 43–44 dodano ekran powitalny z osobnym wejściem do lokalnego demo, systemowy ekran startowy, ikonę adaptacyjną, nocny wariant znaku, ilustrację lasu i pomoc. Wygląd zapisuje Preferences DataStore z migracją poprzedniego wyboru. Link HTTPS do aktywacji konta może otworzyć Android po skonfigurowaniu App Links. Dostępna jest też ponowna wysyłka dla zalogowanego użytkownika bez weryfikacji.

Zweryfikowany klient otrzymał pięć zakładek, administrator osobny pasek. Katalog z API ma wyszukiwanie, ilustracje i przykładowy skład. Kalendarz grupuje dostawy różnych zamówień według dnia, a wybrana porcja pokazuje gramaturę składników, alergeny i makroskładniki. Przy zakupie dostępność oraz uzasadnienia blokad pochodzą z FastAPI. Dodano odświeżanie gestem, animacje i tymczasowy widok ładowania. [Mapa ekranów i kodu](docs/ui/interfejs.md#powiązanie-ekranów-z-kodem)

Po pobraniu zależności DataStore końcowa budowa Gradle `:app:assembleDebug --offline` zakończyła się sukcesem. Metadane APK wskazują pakiet `pl.dietaudzika.app` i minimalne API 26. Nie uruchamiano emulatora ani testów. W fazie testów trzeba uwzględnić jawne wejście do demo w starszych scenariuszach Compose, sprawdzić odtworzenie stanu, powiększony tekst, migrację ustawień, przełączanie kont i uprawnień, App Links, wiele dostaw jednego dnia i płatności sandbox. Następny krok to przegląd pozostałych wymagań technicznych i kryteriów odbioru przed rozpoczęciem testów.

## Dokumentacja i przygotowanie prezentacji (rozdziały 42–43)

[README](README.md#dokumentacja-techniczna-i-akademicka) prowadzi do instrukcji uruchomienia, pięciu diagramów architektury, dziewięciu sekwencji, opisu 15 algorytmów, interfejsu i inwentarza testów. Uzupełniono model DBML o politykę cenową, opisano 42 tabele i 11 migracji. Dodano [11 zapytań SQL](docs/database/raporty.sql) oraz [scenariusz dla prowadzącego](docs/prezentacja.md) z wariantem na wypadek niedostępności usług.

Importer lokalny obsługuje zwykły import oraz przygotowanie świeżego zestawu przed rozliczeniem. Parametr `--presentation-job` uruchamia pojedynczo domykanie dostaw, obsługę punktów albo przygotowanie ofert dla konta pokazowego. Wysyłkę z kolejki nadal prowadzi worker. Podczas tej zmiany nie importowano danych ani nie wysyłano poczty.

Sprawdzono statycznie lokalne odnośniki i kotwice Markdown, zgodność listy tabel z migracjami, obecność opisów 33 funkcji Pytest i 16 testów Androida oraz składnię obu bloków PowerShell w scenariuszu. Ruff, kontrola formatowania 61 plików, kompilacja zmienionych modułów i odczyt pomocy CLI zakończyły się poprawnie. Nie uruchamiano zestawów testowych ani zapytań SQL. Renderowanie diagramów, wykonanie zadań na PostgreSQL, odbiór Mailpit, nowe zrzuty klienta z API i pomiar pokrycia pozostają do weryfikacji. Wcześniejsze wyniki i obrazy opisano jako historyczne.

Następny krok implementacyjny to porównanie ekranów i nawigacji Androida z rozdziałami 8, 43 i 44, uzupełnienie braków i sprawdzenie oddzielenia demo od sesji z API.

## Lokalne dane prezentacyjne

Dodano opcję `--presentation` w importerze danych. Rozszerza podstawowe demo o osobnego klienta z pierwszym hasłem ustawianym przez Mailpit, trzy zakupy, dostawy na dziś i jutro, historię anulowania, partie punktów i dane do statystyk. Import wywołuje rozliczenie minionych dostaw i punktów dla nowego konta. Identyfikator konta i blokada transakcyjna zabezpieczają ponowienie importu. [Konto i przebieg prezentacji](docs/database/uruchomienie.md#konto-pokazowe-w-androidzie)

Zbudowano lokalny obraz Docker. Analiza i kontrola formatowania Ruff, kompilacja modułu oraz odczyt pomocy CLI zakończyły się poprawnie. Import na czystej i istniejącej bazie PostgreSQL, powtórzenie importu, odbiór poczty, saldo i logowanie na Androidzie pozostają do fazy testów po implementacji.

## Pipeline GitHub Actions dla backendu

Dodano workflow CI/CD z filtrowaniem ścieżek dla pushów i pull requestów oraz ręcznym uruchomieniem. CI obejmuje instalację zależności, Ruff, testy jednostkowe i integracyjne na PostgreSQL 17, raporty JUnit i pokrycia, dwukrotne zastosowanie migracji z wycofaniem między przebiegami oraz budowę obrazu. Po udanym CI na chronionej gałęzi domyślnej CD zleca Render wdrożenie API i workera ze wskazanego SHA, czeka na wynik każdej usługi i odczytuje publiczny stan gotowości. Dodano instrukcję konfiguracji środowiska `demo` i procedurę wycofania częściowego wdrożenia. [Workflow i obsługa wdrożeń](docs/deployment/render.md#github-actions-dla-backendu)

Statycznie sprawdzono workflow narzędziem actionlint, składnię 12 bloków powłoki, Ruff i kompilację Pythona. Pytest w trybie samego wykrywania rozpoznał 1 przypadek jednostkowy i 34 integracyjne. Wykonanie testów pozostaje w osobnej fazie po implementacji. Rzeczywisty przebieg CI/CD wymaga repozytorium na GitHubie, chronionej gałęzi oraz skonfigurowanych usług Render. Następny etap implementacji to uzupełnienie danych demonstracyjnych z rozdziału 41.

## Konfiguracja zdalnego demo na Render

Dodano Blueprint dla API, workera i prywatnego PostgreSQL 17 we Frankfurcie, z migracjami i importem katalogu przed startem obu procesów. Backend przyjmuje adres bazy nadawany przez hosting i generuje odnośniki do zdjęć z publicznym adresem HTTPS. Instrukcja obejmuje koszt, konfigurację SMTP i Przelewy24 Sandbox oraz przygotowanie APK dla rzeczywistego hosta. [Konfiguracja demo](docs/deployment/render.md)

Lokalna walidacja `render.yaml` względem schematu pobranego z Render zakończyła się bez błędów. Zbudowano obraz Docker, wykonano analizę Ruff i kompilację zmienionych modułów. Projekt wymaga jeszcze udostępnienia repozytorium na koncie Git połączonym z Render i zgody właściciela na utworzenie płatnych zasobów. Do odbioru po wdrożeniu pozostają publiczna gotowość API, praca workera, wysyłka SMTP, callback sandbox i połączenie Androida. Kolejny etap implementacji to pipeline GitHub Actions dla backendu.

## FastAPI i worker w Docker Compose

Dodano lokalne usługi `api`, `worker` i `init` obok PostgreSQL i Mailpit. Jeden obraz z przypiętymi zależnościami obsługuje wszystkie trzy procesy. Usługa inicjalizacji obejmuje migracje i import katalogu wspólną transakcją. Compose czeka na jej powodzenie przed startem backendu. Dołączono przykład konfiguracji bez sekretów i instrukcję dla nowego lub istniejącego stanowiska. [Uruchomienie w Compose](docs/api/uruchomienie.md#uruchomienie-w-docker-compose)

Docker Desktop zbudował obraz `dieta-udzika-backend:local`. Kontrola zależności `pip check`, walidacja Compose, Ruff i kompilacja zmienionych modułów zakończyły się poprawnie. W jednorazowym kontenerze bez sieci zaimportowano moduły API, workera i inicjalizacji z UID 10001, odczytano kontrakt OpenAPI (65 ścieżek), osiem obrazów diet i 11 rewizji Alembic. Uruchomienie pełnego zestawu na pustym i istniejącym woluminie, gotowość usług oraz dostarczenie poczty pozostają w fazie testów po implementacji. Następny etap obejmuje konfigurację zdalnego środowiska demonstracyjnego backendu i PostgreSQL.

## Kontrola spójności cykli jadłospisu

Dodano godzinowe zadanie workera i osobny tryb diagnostyczny tylko do odczytu. Kontrola sprawdza pokrycie kalendarza wersjami, wspólną numerację dni cyklu i kompletność menu aktywnych diet. Dla każdego dnia przelicza porcje wszystkich siedmiu kaloryczności tym samym kodem co API. Błąd danych trafia do logu, a wynik zadania cyklicznego do historii przebiegów. [Zakres kontroli i polecenie diagnostyczne](docs/api/uruchomienie.md#kontrola-spójności-jadłospisów)

Ruff zakończył analizę backendu bez błędów. Sprawdzono format i kompilację czterech modułów oraz pomoc CLI workera. Sprawdzenie katalogu w PostgreSQL, reakcji na luki i błędne receptury oraz ponowienia po naprawie danych pozostaje w fazie testów po implementacji. Następny etap prac obejmuje kontenery FastAPI i workera w Docker Compose.

## Automatyczne zamykanie dostaw i zamówień

Dodano godzinowe zadanie `delivery_completion`. Obejmuje minione dni opłaconych zamówień według daty w Warszawie, także po przerwie w pracy. Zamyka zamówienie, gdy co najmniej jedną dostawę zrealizowano i nie pozostał żaden zaplanowany termin. Odczyt historii uwzględnia wersję diety i porcji sprzed automatycznej zmiany statusu. W planie odnotowano również wygaszanie nieopłaconych zamówień obsługiwane już przez zadanie portfeli. [Zasady zamykania dostaw](docs/api/uruchomienie.md#zamykanie-dostaw)

Ruff zakończył analizę backendu bez błędów. Sprawdzono format i kompilację trzech zmienionych modułów Pythona oraz uruchomiono pomoc CLI workera. Sprawdzenie przejścia przez północ, ponowienia po przerwie, równoczesnej zmiany dostawy i zachowania danych archiwalnych w PostgreSQL pozostaje w fazie testów po implementacji.

## Statystyki własnych zakupów

W historii zamówień Androida dodano sekcję **Moje statystyki zakupów**. Operacja `GET /api/v1/users/me/statistics` korzysta z tożsamości zweryfikowanego konta oraz wspólnych obliczeń z panelem administratora. Zwraca liczby opłaconych i ponownych zamówień, zaplanowanych i zrealizowanych dostaw oraz sumę zweryfikowanych wpłat i dopłat P24 Sandbox. Sekcję można odświeżyć niezależnie od listy zamówień. [Definicje wskaźników klienta](docs/api/uruchomienie.md#statystyki-własnych-zakupów)

Kompilacja Androida offline zakończyła się poprawnie. Sprawdzono obecność kodu sekcji w APK i wykonano analizę backendu Ruff. Statyczna kontrola potwierdziła uwierzytelnienie operacji, brak parametrów wyboru użytkownika i pięć wymaganych pól kontraktu. FastAPI rejestruje wszystkie 69 operacji opisanych w bieżącym kontrakcie. Porównanie danych dla różnych kont i statusów zamówień z PostgreSQL oraz odbiór Androida pozostają w zaplanowanej fazie testów.

## Płatności i dopłaty w panelu administratora

Dodano odczyt prób płatności za wybrany okres oraz ekran **Płatności i dopłaty**. Każda pozycja zawiera datę utworzenia, kwotę, operatora, status, identyfikator płatności i numer zamówienia. Można przejść do zamówienia także z dopłaty za zmianę dostawy. Lista i szczegóły zamówienia korzystają ze wspólnego odczytu prób. Raport obejmuje pełne dni w strefie Europe/Warsaw i uwzględnia próby o wszystkich statusach. [Opis panelu rozliczeń](docs/api/uruchomienie.md#zestawienie-płatności-administratora)

Zbudowano APK debug offline i potwierdzono obecność ekranu w pakiecie. Ruff zakończył analizę backendu bez błędów. Statycznie sprawdzono rolę administratora, parametry trasy i pola odpowiedzi OpenAPI. Porównanie listy z PostgreSQL, rozliczenia sandbox i przejście do zamówienia na emulatorze pozostają do fazy testów po implementacji. Kolejny etap obejmuje statystyki zakupów na własnym koncie klienta.

## Lista dostaw administratora

Dodano ekran **Dostawy na dzień** w Centrum dowodzenia dzika oraz odczyty listy i szczegółów pojedynczej dostawy w FastAPI. Lista dla wskazanego dnia zawiera opłacone dostawy zaplanowane i zrealizowane, dane odbiorcy, adres, wskazówki, dietę, kaloryczność i status. Szczegóły pokazują menu i historię zmian. Przejście do zamówienia umożliwia powrót do wybranej daty i strony wyników. [Instrukcja panelu dostaw](docs/api/uruchomienie.md#lista-dostaw-administratora)

Zbudowano APK debug offline i potwierdzono obecność ekranu w pakiecie. Gradle zgłosił ostrzeżenie o wersji XML metadanych Android SDK. Analiza Ruff zakończyła się poprawnie. Statycznie sprawdzono kontrakt OpenAPI, parametry i przypisanie obu tras do roli administratora. Odczyt danych z PostgreSQL, zmiana adresu lub terminu, anulowanie, paginacja i przejście do zamówienia na emulatorze pozostają do fazy testów po implementacji.

## Raport produkcyjny porcji

Dodano odczyt `GET /api/v1/admin/production-summary` i ekran raportu w Centrum dowodzenia dzika. Dla zaplanowanych, opłaconych dostaw w wybranym okresie PostgreSQL liczy włączone porcje i sumuje ich zapisane masy. Każdy wiersz odpowiada jednemu dniowi, diecie, kaloryczności i posiłkowi. Raport korzysta z aktualnego terminu i wariantu dostawy po zastosowaniu zmian. [Opis raportu](docs/api/uruchomienie.md#raport-produkcyjny)

Kompilacja Androida `:app:assembleDebug --offline` przeszła poprawnie. Potwierdzono obecność ekranu w pakiecie debug. Ruff zaakceptował backend. Statycznie sprawdzono rolę administratora, parametry trasy i pola odpowiedzi opisane w OpenAPI. Porównanie wyników z danymi PostgreSQL po zmianie lub anulowaniu dostawy oraz sprawdzenie stronicowania na emulatorze pozostają do fazy testów po implementacji.

## Zapotrzebowanie kuchni i eksport CSV

Dodano odczyt zapotrzebowania z PostgreSQL, eksport CSV oraz ekran administracyjny w Androidzie. Zestawienie obejmuje jeden dzień lub przedział, liczy dzienne zestawy i posiłki według rodzaju diety, sumuje zapisane gramatury uwzględnionych porcji i grupuje składniki według kategorii. Filtry działają także przy eksporcie wszystkich stron do pliku. Przyjęty przelicznik dla jaja kurzego wynosi 50 g masy netto na sztukę. Migracja uzupełnia katalog istniejącej bazy. [Zasady raportu i eksportu](docs/api/uruchomienie.md#zapotrzebowanie-kuchni)

Zbudowano APK debug offline i potwierdzono obecność ekranu w pakiecie. Gradle zgłosił ostrzeżenie o wersji XML metadanych Android SDK. Ruff zakończył analizę backendu bez błędów. Sprawdzono kontrakt OpenAPI, formaty odpowiedzi, parametry i przypisanie obu tras do roli administratora. Alembic rozpoznaje rewizję `0011_kitchen_units` jako najnowszą. Jej zastosowanie w istniejącej bazie pozostaje do wykonania. Porównanie ilości przed i po zmianach w PostgreSQL oraz zapis i odczyt CSV na emulatorze należą do fazy testów po implementacji.

## Statystyki zbiorcze administratora

Rozszerzono Centrum dowodzenia dzika o konta, aktywnych klientów i zamówienia, dostawy na dziś i jutro, przyszłe i anulowane terminy. Dodano raport sprzedaży za cały okres lub wybrane daty, karty rozliczeń oraz wykres zamówień według diety. PostgreSQL klasyfikuje powracających klientów według pełnej historii ich opłaconych zakupów. Raport rozdziela wpłaty P24 Sandbox, ich część przeznaczoną na dopłaty, wpłaty demonstracyjne i wydane punkty.

8 grudnia zbudowano APK debug w trybie offline i sprawdzono obecność nowego ekranu w pakiecie. Ruff zakończył analizę backendu bez błędów. Statycznie sprawdzono przypisanie roli administratora, parametry tras i pola kontraktu OpenAPI. Porównanie liczb z transakcjami w PostgreSQL oraz odbiór na emulatorze są zaplanowane po zakończeniu implementacji. [Opis wskaźników i wyboru okresu](docs/api/uruchomienie.md#statystyki-administratora)

## Lista klientów i podsumowanie zakupów

Dodano wyszukiwanie klientów i szczegóły konta w panelu administratora w FastAPI i Androidzie. Karta klienta pokazuje opłacone i ponowne zakupy, przedłużenia, statusy dostaw, najczęściej wybieraną dietę, wpłaty i dostępne punkty. Historia prowadzi do szczegółów konkretnego zamówienia. Nowe wyceny z ofertą zapisują informację o potwierdzeniu kodu z e-maila. Starsze zamówienia z ofertą i nieustalonym źródłem są wykazywane osobno.

Kompilacja Androida `:app:assembleDebug --offline` zakończyła się powodzeniem. Sprawdzono obecność kodu panelu w APK, poprawność odwołań OpenAPI i przypisanie obu tras do roli administratora. Analiza `ruff check backend` zakończyła się poprawnie. Próby na kontach klienta i administratora, porównanie agregatów z danymi PostgreSQL i przejście ścieżki zakupu na emulatorze pozostają do fazy testów po implementacji. [Opis panelu klientów](docs/api/uruchomienie.md#klienci-w-panelu-administratora)

## Lista i szczegóły zamówień administratora

Dodano odczyt zamówień klientów w FastAPI i dwie strony w aplikacji Android. Administrator może łączyć wyszukiwanie po numerze ze statusem i filtrami dostawy według dat, miasta i diety. Szczegóły obejmują kontakt klienta, dane zamówienia, płatności i dopłaty, a dla poszczególnych terminów adres dostawy, menu oraz historię zmian i anulowań. Zapytania o posiłki i historię obsługują całą stronę dostaw. Oba endpointy wymagają zweryfikowanego konta z rolą administratora.

Wyniki z 8 grudnia obejmują poprawną kompilację `:app:assembleDebug --offline`, obecność ekranów w APK, poprawną analizę `ruff check backend` i kontrolę statyczną kontraktu OpenAPI oraz przypisania roli do obu tras. Próby na kontach klienta i administratora, wyniki filtrów i przewijanie stron na emulatorze z PostgreSQL pozostają do fazy testów. [Instrukcja panelu zamówień](docs/api/uruchomienie.md#zamówienia-w-panelu-administratora)

## Leśna skarbonka w Androidzie

Dodano portfel zalogowanego klienta, dostępny z dolnej zakładki Punkty i ze Startu. Ekran korzysta z czterech operacji FastAPI. Pokazuje dostępne i zarezerwowane punkty, równowartość w złotych, najbliższe wygaśnięcie, liczbę punktów wygasających w ciągu 30 dni, aktywne partie oraz historię. Filtr pokazuje partie wygasające w ciągu 7 lub 30 dni. API uzupełnia wpisy o numer powiązanego zamówienia i rodzaj zmiany, jeśli te dane zostały zapisane. Portfel prowadzi do katalogu diet. Wersja demonstracyjna zachowuje odrębny lokalny portfel.

Kompilacja `:app:assembleDebug --offline` i analiza `ruff check backend` zakończyły się poprawnie. Sprawdzono kontrakt OpenAPI i obecność nowego ekranu w APK. Odczyt rzeczywistego salda, rezerwacje, wygaśnięcia i stronicowanie na emulatorze z PostgreSQL pozostają do fazy testów. [Instrukcja portfela](docs/api/uruchomienie.md#leśna-skarbonka)

## Rabat za przedłużenie diety

Dodano wyszukiwanie zamówień trzy dni przed ostatnią zaplanowaną dostawą, wiadomość z przyciskiem, siedmiodniowy token oraz API weryfikacji i listy ofert właściciela. Android obsługuje wejście z linku HTTPS przed zalogowaniem, ręczne podanie kodu z Mailpita i przedłużenie z historii zamówienia. Oferta trafia do istniejącej wyceny i rozliczenia zakupu. Rezerwacja zamówienia z rabatem kończy się najpóźniej wraz z ważnością oferty.

Skompilowano APK debug. Analiza statyczna Ruff zakończyła się poprawnie, a kontrakt FastAPI zawiera obie operacje promocji. Wysyłka przez SMTP, otwarcie linku na urządzeniu, rezerwacja przy równoległych zakupach i zużycie oferty po płatności P24 Sandbox pozostają do sprawdzenia w fazie testów. [Instrukcja przedłużenia](docs/api/uruchomienie.md#rabat-za-przedłużenie)

## Zmiany kilku dostaw jednego zamówienia

Dodano wybór dni i parametrów w Androidzie, wspólną wycenę FastAPI, potwierdzenie z ponowieniem oraz odczyt bieżącego rozliczenia. Jedna grupa może łączyć zmianę diety, kaloryczności, posiłku, adresu i terminu w różnych dniach. Backend rozlicza zwroty i dopłaty oddzielnie. Przy wpłacie pieniężnej zapis zmian i rozliczenie wszystkich porcji następują w transakcji po weryfikacji P24 Sandbox. Historia zachowuje rodzaj i kwoty dla każdego dnia.

Skompilowano APK debug, analiza statyczna Ruff zakończyła się poprawnie, a kontrakt OpenAPI udostępnia trzy nowe operacje. Alembic wskazuje nową rewizję `0010_group_changes` jako aktualną wersję schematu. Lokalny PostgreSQL był wyłączony, więc migracja czeka na zastosowanie. Sprawdzenie na emulatorze z bazą, przerwaną płatnością i ponowieniem pozostaje do fazy testów. [Instrukcja zmiany kilku dostaw](docs/api/uruchomienie.md#zmiana-kilku-dostaw)

## Anulowanie kilku dostaw w Androidzie

Z kalendarza na ekranie Start i ze szczegółów zamówienia w historii klient może wybrać kilka terminów jednego zamówienia. Lista obejmuje dni dopuszczone przez FastAPI. Ekran pokazuje wybrane daty, łączny zwrot punktów i ważność wyceny. Jedno potwierdzenie rozlicza całą grupę. Po utracie połączenia Android używa zapisanego identyfikatora tej samej wyceny do pobrania wyniku. Potwierdzenie pokazuje zwrot za każdy dzień.

Skompilowano APK debug poleceniem `:app:assembleDebug --offline` i sprawdzono obecność obu operacji POST w kontrakcie OpenAPI. Pełny przebieg na emulatorze z PostgreSQL, w tym ponowienie po przerwanym połączeniu, pozostaje do sprawdzenia w fazie testów. [Instrukcja anulowania](docs/api/uruchomienie.md#anulowanie-kilku-dostaw)

## Zmiany pojedynczej dostawy w Androidzie — kod dodany i APK skompilowane

Szczegóły dostawy z kalendarza i historii prowadzą do wyceny zmiany diety, kaloryczności, adresu, terminu, usunięcia lub przywrócenia jednego posiłku oraz anulowania dnia. Android pokazuje propozycję i skutki finansowe z FastAPI przed potwierdzeniem. Można pokryć dopłatę punktami albo wybrać ich część i rozliczyć resztę przez P24 Sandbox. API udostępnia kwotę, zarezerwowane punkty, termin i ostatnią próbę płatności dla oczekującej zmiany. Po powrocie do dostawy klient może wznowić jej opłacanie. Przed zakupem klient otrzymuje informację o punktowym zwrocie za anulowaną dostawę.

Wyniki tego etapu obejmują udaną kompilację `:app:assembleDebug`, poprawną analizę `ruff check backend` i odczyt kontraktu OpenAPI. Pełny przebieg zmian, naliczanie zwrotów i dopłaty z emulatorem, PostgreSQL oraz operatorem pozostają do sprawdzenia w fazie testów. Następna praca obejmuje wybór kilku dostaw, wspólną wycenę i atomowe zatwierdzenie anulowania. [Zmiana dostawy w Androidzie](docs/api/uruchomienie.md#zmiana-pojedynczej-dostawy-w-androidzie)

## Historia zamówień i ponowny zakup — kod dodany i APK skompilowane

Android umożliwia przejście od listy zamówień do szczegółów zakupu i dostawy. FastAPI udostępnia początkową dietę i kaloryczność, liczby zrealizowanych i anulowanych dostaw, zweryfikowane wpłaty P24 oraz przyznane i przywrócone punkty. Archiwalna wpłata demonstracyjna ma odrębne oznaczenie. Ponowny zakup korzysta z aktualnego katalogu, nowych terminów i nowej wyceny; użytkownik może też wybrać inną dietę, gdy poprzednia została wycofana.

Zbudowano `:app:assembleDebug` i wykonano analizę Ruff. Weryfikacja podczas pracy z rzeczywistym PostgreSQL i emulatorem pozostaje w fazie testów po implementacji. Kolejny etap obejmuje zmiany pojedynczej dostawy z poziomu aplikacji, w tym pokazanie kosztu lub zwrotu przed zatwierdzeniem. [Instrukcja historii zamówień](docs/api/uruchomienie.md#historia-zamówień-i-dostaw)

## Przelewy24 Sandbox — integracja zaimplementowana, oczekuje na próbę z operatorem

Dodano rejestrację płatności za zamówienie lub modyfikację, kontrolę właściciela, podpisy SHA-384 i weryfikację serwerową u operatora. Rozliczenie obejmuje punkty, pieniądze przypisane do porcji, aktywację zamówienia albo zastosowanie zmiany i kolejkę powiadomień. Podwójne powiadomienie, anulowana próba i rozliczenie po terminie mają oddzielną obsługę. W Androidzie klient może znaleźć oczekujące zamówienie na ekranie Start, otworzyć sandbox w przeglądarce, odczytać status, anulować próbę i ponowić płatność. Obsługa ma procedurę uzgodnienia zwrotu z operatorem. [Konfiguracja i obsługa sandboxa](docs/api/uruchomienie.md#przelewy24-sandbox)

Kompilacja Androida `:app:assembleDebug` i analiza `ruff check backend` zakończyły się powodzeniem. Alembic rozpoznaje migrację `0009_p24_redirect`. Migracja pozostaje do zastosowania w bazie. Lokalna konfiguracja nie zawiera danych sprzedawcy P24 ani publicznego adresu callbacku. Nie rejestrowano transakcji u operatora. Próba na emulatorze z PostgreSQL, płatność w sandboxie i potwierdzenie dostarczenia wiadomości należą do fazy testów po implementacji. Kolejny etap obejmuje historię zamówień, szczegóły dostaw i ponowny zakup w Androidzie.

## Zakup z punktami i potwierdzenie zamówienia w Androidzie

Po wyborze dat klient widzi podsumowanie diety, adresu, terminów, rabatów, punktów, oszczędności i kwoty do zapłaty. Może pominąć punkty, wpisać część salda lub użyć maksymalnej wartości dopuszczonej przez wycenę i portfel. Każda zmiana liczby punktów wymaga pobrania wyceny z FastAPI przed złożeniem zamówienia. Klient odczytuje aktualny stan zamówienia, w tym aktywację przy pełnym rozliczeniu punktami, oczekiwanie na płatność lub wygaśnięcie. Po przerwaniu potwierdzenia ten sam użytkownik może otworzyć je ze Startu. Aplikacja zapisuje identyfikator przed wysłaniem i używa tego samego klucza przy ponowieniu.

Kompilacja Androida `:app:assembleDebug` zakończyła się powodzeniem. Ruff zaakceptował backend. Scenariusze z emulatorem, PostgreSQL, utratą połączenia i równoczesnym wykorzystaniem punktów pozostają w zaplanowanej fazie testów. Następnym etapem implementacji jest rejestracja i weryfikacja płatności Przelewy24 Sandbox. [Zakup z punktami w Androidzie](docs/api/uruchomienie.md#zakup-z-punktami-w-androidzie)

## Adresy dostawy, terminy i wycena w Androidzie

Dodano książkę adresową w Profilu i w konfiguratorze zakupu. Klient może sprawdzić, zapisać, zmienić i usunąć adres oraz wskazać domyślny. FastAPI geokoduje budynek, wyznacza najbliższe spośród 18 miast i akceptuje odległość do 50 km włącznie. Klient otrzymuje osobne komunikaty dla adresu poza zasięgiem, braku jednoznacznego wyniku i niedostępności usługi. Przy zakupie można wskazać adres, zaznaczyć daty lub wygenerować je według reguł kalendarza i pobrać z API cenę przed wykorzystaniem punktów wraz z czasem ważności wyceny.

Kompilacja Androida `:app:assembleDebug` zakończyła się powodzeniem. APK zawiera oba nowe ekrany. Ruff zaakceptował backend. FastAPI rejestruje 45 z 61 operacji kontraktu pod prefiksem `/api/v1`, w tym sześć dotyczących adresów. Alembic rozpoznaje migrację `0008_geocoding_precision`. W tym przebiegu lokalna usługa Docker była niedostępna. Zastosowanie migracji, rozpoznanie adresu przez prywatny geokoder i zakup na emulatorze z PostgreSQL pozostają do weryfikacji. Testy funkcjonalne są zaplanowane po implementacji. Następna praca obejmuje punkty i potwierdzenie zamówienia w Androidzie, a potem rozliczenie w sandboxie. [Konfiguracja geokodera](docs/api/uruchomienie.md#adresy-i-zasięg-dostaw)

## Ekran po zalogowaniu — kod dodany i APK skompilowane

Po zalogowaniu lub przywróceniu sesji Android pobiera profil z FastAPI. Klient bez aktywnego zamówienia widzi katalog diet, a klient z zamówieniami ma wybór zamówienia i dnia, najbliższą dostawę, liczbę pozostałych dostaw, ostatni termin, kaloryczność, jadłospis, saldo oraz promocje. Wybór nowej diety lub przedłużenia otwiera katalog, warianty i wycenę dla zadanej liczby dni. Przeglądanie katalogu jest dostępne przed potwierdzeniem adresu e-mail. Konto administratora otrzymuje podsumowanie z API chronionego rolą. Widoki demonstracyjne są dostępne przed zalogowaniem.

Zakończono kompilację `:app:assembleDebug` i analizę `ruff check backend`. FastAPI rejestruje 40 z 61 operacji kontraktu `/api/v1`, w tym oba nowe panele. Scenariusze z emulatorem, PostgreSQL, kilkoma zamówieniami oraz odmową dostępu do danych administracyjnych pozostają do weryfikacji w fazie testów. Następny etap obejmuje adresy dostaw i sprawdzanie zasięgu 50 km. [Panele po zalogowaniu](docs/api/uruchomienie.md#panele-po-zalogowaniu)

## Usuwanie konta — kod dodany i APK skompilowane

W Profilu użytkownik wpisuje aktualne hasło i zatwierdza usunięcie w osobnym oknie z adresem konta. FastAPI sprawdza zamówienia, płatności, zmiany dostaw i rezerwacje punktów. Po rozliczeniu zobowiązań może zakończyć sesje, usunąć tokeny oraz dane identyfikacyjne i adresowe. Operacja obejmuje także archiwalne adresy zapisane w dostawach i historii zmian. Kwoty, pozycje zamówień i zapisy księgowe są zachowywane.

Zakończono kompilację `:app:assembleDebug` i analizę Ruff. W APK potwierdzono obecność formularza, a w kontrakcie FastAPI operację `DELETE /api/v1/users/me`. Alembic wskazał `0007_history_redaction` jako najnowszą migrację. Lokalny silnik Dockera był niedostępny, więc migracja czeka na zastosowanie. W fazie testów pozostają m.in. odmowa dla aktywnych zamówień i otwartych płatności, równoległy zakup i usuwanie, ponowienie po utracie odpowiedzi, kontrola danych po anonimizacji oraz logowanie na pozostałych urządzeniach. [Usuwanie konta](docs/api/uruchomienie.md#usuwanie-konta)

## Zmiana adresu e-mail — kod dodany i APK skompilowane

W Profilu użytkownik podaje nowy adres i aktualne hasło. Link potwierdzający działa przez 24 godziny i wymaga sesji właściciela konta. Można go otworzyć w Androidzie albo przenieść kod z przeglądarki do aplikacji. Po potwierdzeniu backend ustawia nowy login, kończy wcześniejsze sesje, unieważnia stare linki resetowania hasła i zleca powiadomienie na dotychczasowy adres. Nowszy wniosek zastępuje wcześniejszy.

Zakończono kompilację `:app:assembleDebug`, analizę Ruff i sprawdzenie składni skryptu strony. W gotowym APK sprawdzono obecność formularza i ścieżki linku w manifeście. FastAPI udostępnia obie operacje w OpenAPI. Alembic wskazał `0006_email_change` jako najnowszą migrację. Lokalny silnik Dockera był niedostępny, więc migracja czeka na zastosowanie. Pełny przebieg z emulatorem, PostgreSQL i Mailpit, w tym konflikt dwóch kont o ten sam adres, pozostaje do sprawdzenia w fazie testów. [Instrukcja zmiany adresu](docs/api/uruchomienie.md#zmiana-adresu-e-mail)

## Odzyskiwanie i zmiana hasła — kod dodany, APK skompilowane

Android ma formularz zgłoszenia utraty hasła, ekran ustawienia nowego hasła z linku oraz zmianę hasła po podaniu aktualnego. FastAPI wystawia jednorazowy link na 30 minut i udostępnia również formularz przeglądarkowy. Worker sprawdza aktualność linku przed wysyłką. Zapis nowego hasła kończy sesje, zamyka pozostałe linki i zleca powiadomienie na potwierdzony adres.

Zakończono kompilację `:app:assembleDebug`, analizę Ruff i sprawdzenie składni JavaScript. Alembic wskazał `0005_password_change` jako najnowszą migrację. Lokalny silnik Dockera był niedostępny, więc migracja czeka na zastosowanie. Wysyłka przez Mailpit, reset i zmiana na emulatorze, równoległe próby użycia linku oraz unieważnienie sesji na kilku urządzeniach czekają na fazę testów. Weryfikacja Android App Links na docelowej domenie wymaga konfiguracji HTTPS i odcisku certyfikatu aplikacji. [Konfiguracja odzyskiwania hasła](docs/api/uruchomienie.md#odzyskiwanie-i-zmiana-hasła)

## Logowanie i sesje urządzeń — kod dodany, APK skompilowane

Zakładka Profil przyjmuje e-mail i hasło, pobiera z FastAPI dane właściciela oraz jego rolę. Token dostępu jest ważny 15 minut. Każde logowanie rozpoczyna oddzielną sesję z terminem 30 dni od logowania. PostgreSQL przechowuje skróty jednorazowych tokenów odświeżania. Wylogowanie lub ponowne użycie zużytego tokena unieważnia sesję tego urządzenia. Android szyfruje token odświeżania z użyciem Android Keystore, automatycznie odnawia sesję i obsługuje wylogowanie offline.

Zakończono kompilację `:app:assembleDebug` i analizę `ruff check backend`. Logowanie na emulatorze z PostgreSQL, rotacja równoległa i po restarcie, wygaśnięcie oraz wylogowanie online i offline czekają na osobną fazę testów. Przekierowania do panelu administratora lub klienta według aktywnych zamówień pozostają w planie. [Obsługa sesji](docs/api/uruchomienie.md#logowanie-i-sesje)

## Rejestracja klienta i potwierdzenie adresu — kod dodany, APK skompilowane

W zakładce Profil dodano formularz rejestracji z wyborem daty urodzenia, powtórzeniem hasła, wskaźnikiem jego jakości i potwierdzeniem zasad. FastAPI nadaje rolę klienta, zapisuje hasło jako Argon2id i zleca wysyłkę do weryfikowanego odbiorcy. Link wygasa po 24 godzinach i jest zużywany po potwierdzeniu na stronie. Ponowna wysyłka unieważnia starszy link. Limity prób są wspólne dla procesów API. Migracja `0004_registration` dodaje datę akceptacji zasad i tabelę limitów.

Kompilacja Androida `:app:assembleDebug` zakończyła się powodzeniem. Ruff zakończył analizę backendu bez uwag. Alembic rozpoznał nową migrację jako najnowszą. Lokalny silnik Dockera był wyłączony, więc migracja czeka na zastosowanie. Wysyłka, aktywacja przez link, limity i obsługa równoległych prób pozostają do weryfikacji w fazie testów. [Rejestracja i weryfikacja](docs/api/uruchomienie.md#rejestracja-i-weryfikacja)

## Wysyłka SMTP i lokalny Mailpit — zaimplementowane, oczekują na testy

Worker pobiera wiadomości z kolejki i zapisuje osobny wynik każdej próby. Obsłużono potwierdzenie zamówienia, zmianę dostawy, anulowanie pojedyncze i grupowe, przyznanie punktów oraz przypomnienia punktowe. Zdarzenie przyznania punktów powstaje razem z rozliczeniem zmiany. Przed przekazaniem treści worker sprawdza adres odbiorcy i aktualność wiadomości.

Dodano lokalną skrzynkę Mailpit do Compose oraz konfigurację SMTP przez środowisko. Przejściowe odmowy serwera i błędy połączenia przed wysyłką podlegają ponowieniom. Po utracie odpowiedzi podczas przekazywania treści wpis wymaga sprawdzenia według identyfikatora wiadomości. Ruff oraz `docker compose config --quiet` zakończyły sprawdzenia bez błędów. W tym kroku nie uruchamiano wysyłki. Testy z bazą, serwerem SMTP i równoległymi workerami pozostają w fazie odbioru. [Konfiguracja poczty i wyniki prób](docs/api/uruchomienie.md#poczta-smtp-i-lokalny-mailpit)

## Worker wygaśnięć i przypomnień punktowych — oczekuje na testy

Dodano niezależny od FastAPI proces godzinowy. Przed zaksięgowaniem wygaśnięcia worker blokuje portfel, zwalnia przeterminowane rezerwacje i pobiera niewydaną kwotę. Przypomnienia z progów 30 i 7 dni mają osobne klucze dla każdej partii. Worker pomija nieaktualne oczekujące zlecenia. Przygotowanie treści HTML i tekstowej ponownie uwzględnia aktualny termin, saldo partii i stan konta.

PostgreSQL przechowuje okres wykonania, dzierżawę oraz stan zakończenia. Rozliczenia zakończonych portfeli pozostają zapisane przy awarii procesu. Kolejny cykl nadrabia zaległe wygaśnięcia. Ruff zakończył analizę statyczną backendu bez uwag. Workera nie uruchamiano na bazie. Sprawdzenie współbieżności, wznowień po awarii i progów dat pozostaje do fazy testów. [Instrukcja uruchomienia](docs/api/uruchomienie.md#worker-punktów)

## Leśna skarbonka — odczyt portfela w FastAPI, oczekuje na testy

Dodano cztery operacje dla zalogowanego klienta. Podsumowanie zwraca dostępne i zarezerwowane punkty, sumę punktów wygasających w ciągu 30 dni oraz najbliższy termin. Klient może pobrać aktywne partie, partie wygasające w wybranym okresie i historię księgowań. Wycena zamówienia i zmiany dostawy korzysta ze wspólnego obliczenia salda z księgi i ważnych rezerwacji.

Odczyt pomija przeterminowane partie już z początkiem daty wygaśnięcia w Warszawie. Ruff zakończył analizę bez uwag. Statyczne porównanie kodu z OpenAPI potwierdziło zgodność czterech ścieżek GET portfela. Połączenie ekranu Androida z portfelem pozostaje do implementacji. Testy funkcjonalne i integracyjne pozostają w fazie odbioru. [Przykład odczytu portfela](docs/api/uruchomienie.md#leśna-skarbonka)

## Zbiorcze anulowanie dostaw — backend, oczekuje na testy

Dodano wycenę i potwierdzenie anulowania wybranych dni jednego zamówienia. Wycena podaje listę dni z wersjami i sumę zwrotu. Potwierdzenie przelicza każdy dzień, rozdziela zwrot według źródeł finansowania porcji i zapisuje osobną pozycję historii dla każdej dostawy oraz jedno zdarzenie powiadomienia dla całej operacji. Wszystkie zapisy są w tej samej transakcji PostgreSQL. Ponowienie potwierdzenia z tym samym kluczem odczytuje zapisany wynik.

Ruff zakończył analizę statyczną backendu bez uwag. Testy funkcjonalne i integracyjne pozostają do fazy odbioru, w tym częściowo nieaktualna grupa, wspólna partia punktów dla kilku dni i równoczesne potwierdzenia. Wybór wielu dni w aplikacji Android pozostaje do podłączenia. [Wywołania API](docs/api/uruchomienie.md#anulowanie-kilku-dostaw)

## Potwierdzanie zmian i anulowanie jednej dostawy — oczekuje na testy

Dodano operacje `modify` i `cancel`. W transakcji PostgreSQL kod ponownie sprawdza właściciela, wersję, termin i warunki wyceny. Przy zwrocie część opłacona pieniężnie tworzy nową roczną partię punktów. Punkty wydane wcześniej wracają do pierwotnych partii, a przy przekroczonej dacie ważności księgowany jest też wpis wygaśnięcia. Zastosowana zmiana aktualizuje dzień i porcje, zapisuje historię, audyt i zdarzenie do wysyłki e-maila. Ponowienie tego samego żądania z tym samym kluczem odczytuje zapisaną odpowiedź.

Dopłata w całości punktami jest księgowana przy zatwierdzeniu. Dopłata z częścią pieniężną zapisuje stan `PENDING_PAYMENT` i rezerwuje wybrane punkty. Rozliczenie odpowiedzi operatora i wysyłka e-maila należą do etapu integracji. Testów tego przyrostu nie uruchamiano.

## Wycena zmiany pojedynczej dostawy — zaimplementowana, oczekuje na testy

Dodano `POST /api/v1/orders/{order_id}/days/{day_id}/modification-quote` dla zmiany diety, kaloryczności, adresu, terminu, usunięcia lub przywrócenia posiłku oraz anulowania dnia. Kod zapisuje propozycję i poprzedni stan w PostgreSQL. Odpowiedź zawiera proponowane porcje, rzeczywistą kaloryczność, zwrot, dopłatę, wybrane punkty i pozostałą należność. Oferta jest ważna 15 minut.

Zgodnie z decyzją o kolejności prac w tym kroku nie uruchamiano testów. Wcześniejsze wyniki poniżej dotyczą poprzednich wersji kodu. [Kolejność implementacji i odbioru](IMPLEMENTATION_PLAN.md)

## Etap 4 — historia zamówień i dostaw

Klient może pobrać wszystkie swoje zamówienia lub tylko aktywne, otworzyć zamówienie, przefiltrować dostawy po datach i odczytać szczegóły dnia. Szczegóły zawierają adres, posiłki, alergeny, wartości odżywcze i historię zmian. Serwer wyznacza możliwość edycji z uwzględnieniem terminu dostawy i oczekującej dopłaty. Android nadal korzysta z lokalnych danych demonstracyjnych.

Przeszło 35 testów backendu z PostgreSQL. Test zakupowy potwierdził zachowanie zamówionego jadłospisu i adresu po zmianach w katalogu i książce adresowej. Na działającym API sprawdzono względem OpenAPI dwa zamówienia po 31 dni i 155 porcji. Historia pierwszej dostawy DEMO-31 zawiera zwroty 17,00 pkt i 55,25 pkt. Próba odczytu zamówienia z konta drugiego klienta zwróciła HTTP 404. [Przykład odczytu](docs/api/uruchomienie.md#historia-zamówień-i-dostaw)

## Etap 4 — potwierdzenie zamówienia

`POST /api/v1/orders` przyjmuje identyfikator wyceny i nagłówek `Idempotency-Key`. W pojedynczej transakcji PostgreSQL sprawdza właściciela, ważność, terminy, adres, menu, cenę, promocję i saldo. Utrwala zamówienie oraz kopie adresu i porcji dla dostaw. Kwota pieniężna pozostaje do opłacenia, a pełne pokrycie punktami od razu aktywuje zamówienie. Przy aktywacji koszt każdej porcji ma zapisane źródło punktów i powstaje jedno zdarzenie do późniejszego wysłania potwierdzenia.

Przeszło 30 testów backendu. Na działającym serwerze dwa równoczesne żądania dla fikcyjnego klienta otrzymały identyczną odpowiedź HTTP 201 zgodną z OpenAPI. W bazie powstało jedno zamówienie z 31 dostawami i 155 posiłkami, zarezerwowano 17,00 pkt, a do zapłaty pozostało 2222,75 zł. Oddzielny test równoległych zakupów wykazał, że tę samą pulę punktów mogło zająć tylko jedno zamówienie. [Uruchomienie i scenariusz zakupu](docs/api/uruchomienie.md)

## Etap 4 — wycena z datami, adresem i punktami

`GET /api/v1/addresses` zwraca stronę aktywnych adresów zalogowanego klienta. `POST /api/v1/orders/quote` sprawdza jego adres, daty, wariant, jadłospisy, rabat i dostępność punktów w jednej transakcji. Zapisuje warunki, wersję adresu i jadłospisy dla wybranych terminów. Ponowne wycenienie tych samych dostaw tworzy osobną ofertę. Punkty i kod przedłużenia pozostają dostępne do chwili potwierdzenia zakupu.

Przeszły 23 testy backendu na PostgreSQL. Scenariusze obejmowały m.in. punkty wygasłe i zarezerwowane, pełne pokrycie ceny punktami, odmowę dostępu do cudzego adresu oraz zachowanie kodu przedłużenia przy remisie rabatów. Na lokalnym serwerze wyceniono 31 dostaw Leśnej Uczty, 2000 kcal. Po rabacie i uwzględnieniu 17,00 pkt kwota zapisana w bazie wyniosła 2222,75 zł, a termin ważności 15 minut. Odpowiedzi listy adresów i zapisu wyceny sprawdzono względem OpenAPI. [Przykład przez HTTP](docs/api/uruchomienie.md)

## Etap 4 — kalendarz dostaw FastAPI

Działają trzy chronione operacje kalendarza. Pokazują dostępność z powodami blokad, generują kolejne dni lub sprawdzają domknięty przedział i walidują ręczny wybór. Obowiązuje warszawska data oraz trzy pełne dni wyprzedzenia. Domyślny horyzont ustalono na 730 dni, żeby umożliwić również wybór 365 dostaw z pominięciem weekendów.

Przeszło 18 testów backendu. Sprawdzono m.in. przełom roku, 29 lutego, północ w Warszawie, limity, paginację i ochronę konta. Przez HTTP wygenerowano i poprawnie zwalidowano 31 dostaw od 3 grudnia 2026 do 14 stycznia 2027 z pominięciem weekendów. Odpowiedzi trzech operacji sprawdzono z OpenAPI. Kolejnym zadaniem jest zapisywana wycena dla wybranych dat i zweryfikowanego adresu klienta. [Instrukcja i przykład](docs/api/uruchomienie.md)

## Etap 4 — katalog i wstępna wycena FastAPI

Serwer udostępnia publiczne wyszukiwanie diet z paginacją, szczegóły i ilustracje, warianty z cenami oraz jadłospis na wskazany dzień. Przelicza gramatury i wartości odżywcze, uwzględniając alergeny i ograniczenia składników. Zalogowany, zweryfikowany użytkownik może uzyskać wstępną wycenę ze zniżką ilościową albo własną ważną promocją. Daty, adres i punkty będą częścią późniejszej wyceny końcowej.

Przeszło 11 testów backendu. Przez HTTP sprawdzono wszystkie 56 wariantów menu oraz granice progów rabatowych. Na uruchomionym serwerze Leśna Uczta 2000 kcal na 31 dni kosztowała 2239,75 zł po rabacie 395,25 zł. Lokalny token demonstracyjny jest ważny 15 minut. Rejestracja, logowanie i odświeżanie sesji pozostają w etapie 5. Android korzysta z własnych danych demonstracyjnych. [Uruchomienie FastAPI](docs/api/uruchomienie.md)

## Etap 3 — PostgreSQL, migracje i inicjalizacja

Uruchomiono PostgreSQL 17.12 w Dockerze, na porcie 55432 interfejsu lokalnego. Trzy migracje tworzą model zamówień i katalogu, wersjonowaną politykę cenową oraz kontrolę portfela i finansowania porcji. W bazie są 8 diet, 56 wariantów, 200 receptur, 58 składników, 14 alergenów, 18 miast i 224 dzienne jadłospisy. Osobny import demonstracyjny dodaje dwóch fikcyjnych klientów i trzy zamówienia.

Sześć testów integracyjnych przeszło na rzeczywistym PostgreSQL. Sprawdzono odwracalność migracji, powtarzalność importów, profil administratora z Argon2id, limity diet oraz zgodność operacji finansowych na dwóch niezależnych połączeniach. Dwie próby zatwierdzenia tej samej zmiany dały jeden zwrot. Przywrócone punkty zachowały czas ważności, również po wygaśnięciu. Operator płatności w tych przykładach jest symulowany.

Android nadal korzysta z lokalnego katalogu demonstracyjnego. Kolejny etap to obsługa katalogu i wyceny przez FastAPI. [Uruchomienie i testy](docs/database/uruchomienie.md)

## Etap 2 — model danych i kontrakt API

Gotowy projekt relacyjny obejmuje 40 tabel, 63 klucze obce i 33 ograniczenia CHECK zapisane w DBML. Model uzupełniają diagramy i reguły transakcyjne dla finansowania porcji, zwrotów, FEFO, ponowień, zmian dat i płatności. Specyfikacja OpenAPI 3.1 opisuje 63 operacje, w tym wszystkie 61 wymaganych w rozdziale 32 oraz wstępną wycenę konfiguratora i podgląd grupowego anulowania.

Walidator OpenAPI zaakceptował specyfikację. Parser DBML v2 odczytał wszystkie tabele i relacje, a eksporter wygenerował reprezentację PostgreSQL w pamięci. Skrypt kontraktowy zweryfikował 17 kroków przykładu, w tym wydanie 17,00 pkt na drugi zakup i zwrot 55,25 pkt za anulowanie pierwszej, zmienionej dostawy. Są to sprawdzenia projektu i przykładowych danych. Następne sprawdzenia wymagają zastosowania migracji w PostgreSQL oraz implementacji API.

[Model i ERD](docs/database/model.md) · [Kontrakt API](docs/api/kontrakt.md) · [Weryfikator przykładu](docs/api/verify_contract.py)

## Działa w wersji demonstracyjnej Androida

- Katalog ośmiu diet z ilustracjami, wyszukiwaniem i przykładowym dniem każdej diety.
- Konfiguracja siedmiu kaloryczności, liczby dostaw, podglądu ceny oraz progów rabatowych.
- Ręczne zaznaczanie terminów, automatyczny wybór kolejnych dni, wybór przedziału, pomijanie weekendów i trzy pełne dni wyprzedzenia.
- Formularz adresu z kontrolą wymaganych pól i formatu kodu pocztowego.
- Podsumowanie i edycja wyborów, lokalny zapis szkicu oraz ponowne otwarcie po wznowieniu aplikacji. Podgląd zapisanych dat i możliwość usunięcia zapisu.
- Motyw dzienny, nocny lub systemowy. Polski interfejs, autorski znak dzika, fotografie dań wygenerowane na potrzeby aplikacji.
- Przykładowe opłacone zamówienie z miesięcznym widokiem kalendarza, szczegółami pięciu posiłków i potwierdzaniem anulowania jednego dnia. Portfel wylicza saldo z lokalnych zwrotów i pokazuje terminy wygaśnięcia.
- Zmiana diety na tańszą dla jednej zaplanowanej dostawy. Przed zatwierdzeniem ekran pokazuje datę, dotychczasową i nową cenę oraz zwrot. Po zmianie porcja, skład, makroskładniki i alergeny odpowiadają diecie wybranego dnia. Portfel rozróżnia zmianę diety i anulowanie.

## Weryfikacja

Na emulatorze Medium_Phone z Androidem 17 zainstalowano i uruchomiono aktualizację APK debug. Zrzut nowego ekranu znajduje się w `docs/ui/dostawa.png`. Zrzut pierwszej wersji ekranu Start znajduje się w `docs/ui/start.png`. Regresję na urządzeniu sprawdzono na osobnej instalacji testowej.

| Sprawdzenie | Wynik |
| --- | --- |
| Kompilacja assembleDebug | Zakończona powodzeniem |
| Testy jednostkowe JUnit | 11 przeszło |
| Testy na emulatorze | 4 scenariusze interfejsu i 1 test zapisu przeszły |
| Leśna Uczta, 2000 kcal, 31 dni | 85 zł/dzień, 395,25 zł rabatu, 2239,75 zł po rabacie |
| Wznowienie zapisanego szkicu | Potwierdzone po odtworzeniu aktywności |
| Wyszukanie diety wegańskiej | Potwierdzone filtrowanie, otwarcie szczegółów i powrót |
| Anulowanie jednej dostawy | Potwierdzono wycofanie z dialogu, anulowanie, saldo 72,25 pkt, wpis historii i status w kalendarzu po odtworzeniu aktywności |
| Reguły zwrotu demonstracyjnego | Testy sprawdziły granicę trzech pełnych dni, podwójną próbę anulowania, sumę dwóch zwrotów oraz wygaśnięcie punktów przyznanych 29 lutego |
| Zmiana jednej dostawy | Leśna Uczta → Dzika Klasyka: 17,00 pkt zwrotu, nowy jadłospis po odtworzeniu aktywności i 55,25 pkt za późniejsze anulowanie |
| Aktualizacja zapisanych danych | Poprzedni format anulowania zachowuje saldo. Zatwierdzenie ze starego widoku po zmianie ceny wymaga odświeżenia. |

Polecenia powtórzenia i ścieżka do APK są w README. Zestaw testów nie obejmuje jeszcze wyboru zamkniętego przedziału w systemowym selektorze, pełnej dostępności ani wszystkich rozmiarów ekranów.

## Historyczny zakres pozostały po etapie demonstracyjnym

Obecnie dane, daty i wycena pochodzą z demonstracyjnego źródła Androida. Przykładowe opłacone zamówienie i jego zwroty są niezależne od szkiców zapisywanych w konfiguratorze. Weryfikacja dostępności adresu wymaga dalszej integracji.

Do uzupełnienia pozostają m.in. wiele aktywnych zamówień, zmiany wymagające dopłaty, zmiana kaloryczności i usuwanie posiłków, zbiorcze anulowanie, wydawanie punktów, ekrany uwierzytelniania, historia zamówień i część administratora. Lokalny zapis motywu korzysta obecnie z SharedPreferences, docelowo ma używać DataStore. Następne etapy obejmują bazę i API, algorytmy backendu, integracje, wdrożenie i dokumentację odbiorową według IMPLEMENTATION_PLAN.md.
