# Architektura Dieta Udzika

Projekt rozwiązuje dwa powiązane problemy. Klient musi znać kwotę i warunki zmiany konkretnego dnia. Kuchnia musi dostać listę składników odpowiadającą temu, co pozostanie do przygotowania po zmianach. Łączy je zapis porcji w momencie zakupu i aktualizacja tych samych dostaw przy rozliczeniu zmiany.

## Klient i serwer

```mermaid
flowchart LR
  K[Klient] --> A[Android Kotlin i Compose]
  M[Administrator] --> A
  A -->|JSON HTTP lokalnie lub HTTPS| B[FastAPI]
  B -->|SQL i transakcje| D[(PostgreSQL 17)]
  W[Worker Python] <--> D
  A -.->|Tylko demo bez logowania| L[(Pamięć aplikacji)]
```

Android zbiera wybory, przechowuje stan ekranu, wyświetla błędy i otwiera przeglądarkę do płatności. Przed zalogowaniem prezentuje oznaczoną symulację. Lokalne punkty i szkice nie stanowią zapisu zakupu w bazie. Po zalogowaniu API rozpoznaje właściciela lub administratora, wyznacza daty w Europe/Warsaw, ceny i saldo. Zmiana tekstu na ekranie lub powrót z przeglądarki nie zatwierdza płatności.

## Komponenty

```mermaid
flowchart TB
  MA[MainActivity] --> GN[Główny graf Navigation Compose]
  GN --> UI[Ekrany Compose]
  UI --> S[AccountSession]
  UI --> AV[AccountViewModel i HistoryViewModel]
  AV --> AR[RemoteAccountRepository i RemoteHistoryRepository]
  AR --> S
  UI --> PV[ProfileViewModel i AddressViewModel]
  PV --> PR[RemoteProfileRepository]
  PR --> S
  UI --> AM[AdminViewModel]
  AM --> AD[RemoteAdminRepository]
  AD --> S
  UI --> CV[CheckoutViewModel, ChangeQuoteViewModel, SettlementViewModel, PaymentViewModel]
  CV --> CR[RemoteCheckoutRepository i RemoteSettlementRepository]
  CR --> S
  UI --> N[Navigation Compose w katalogu]
  N --> V[CatalogViewModel i DietViewModel]
  V --> CATALOG[RemoteCatalogRepository]
  CATALOG --> NET[Retrofit i OkHttp]
  S --> NET
  NET --> R[api.py]
  R --> U[access / sessions / registration]
  R --> Q[delivery_dates / addresses / order_quotes]
  Q --> C[catalog / menu / api_common]
  R --> O[orders / change_quotes / change_settlement]
  R --> P[payments / p24 / payment_settlement]
  R --> H[order_history / loyalty / dashboards / kitchen]
  O --> DB[(PostgreSQL)]
  P --> DB
  U --> DB
  Q --> DB
  H --> DB
  J[worker.py] --> T[delivery_jobs / point_jobs / renewals / menu_integrity]
  J --> E[mail_delivery / mail_messages]
  T --> DB
  E --> DB
```

[Router](../backend/api.py) udostępnia operacje opisane w [OpenAPI](api/openapi.json). Moduły dziedzinowe współdzielą bazę. Dzięki temu zapis dnia, źródeł finansowania i historii można zatwierdzić razem. Oddzielny [worker](../backend/worker.py) obsługuje kolejkę i zadania okresowe. Dzierżawa zadania pozwala przejąć niedokończony przebieg. Błąd SMTP pozostawia wiadomość do ponowienia.

## Android i integracje zewnętrzne

Aktywności Androida obsługują cykl życia oraz linki. [DietaApp](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/DietaApp.kt) łączy ekrany z grafem nawigacji. Pakiet `presentation` zawiera ekrany Compose, komponenty, palety i ViewModele. Modele oraz interfejsy repozytoriów są w `domain`, a transport, obsługa sesji, zapis identyfikatorów potwierdzeń i implementacje repozytoriów w `data`. Wspólne formatowanie i komunikaty błędów są w `core`. Pakiet `demo` grupuje lokalny katalog, szkic i symulację dostaw. Kod w `data` i `domain` nie importuje pakietu demonstracyjnego.

Po odrzuceniu odnowienia sesji lub ponownym błędzie 401 po odnowieniu aplikacja usuwa dane logowania i pokazuje na ekranie logowania przyczynę powrotu. Jawne wylogowanie i udana zmiana danych konta mają własne komunikaty. [Obsługa błędów](../mobile/app/src/main/java/pl/dietaudzika/app/core/AccountErrors.kt) rozróżnia m.in. problem z połączeniem, przekroczenie czasu oczekiwania, brak dostępu oraz błąd serwera.

[AccountViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/AccountViewModel.kt) zarządza logowaniem i stanem sekcji konta. [HistoryViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/HistoryViewModel.kt) udostępnia odczyty zamówień i operacji punktowych. [Repozytorium konta](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteAccountRepository.kt) i [repozytorium historii](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteHistoryRepository.kt) mapują odpowiedzi serwera na modele Kotlin.

[AccountSection](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/AccountSection.kt) wyświetla wynik tylko dla bieżącego logowania, widoku, parametrów i numeru odświeżenia. Podczas zmiany sesji ViewModele anulują zadania i odrzucają wcześniejsze wyniki. Identyfikator logowania jest lokalny i nie daje uprawnień do API. Backend weryfikuje token i dostęp do danych. Ponowienie odczytu uruchamia się po użyciu przycisku na ekranie błędu.

[Moduł Hilt](../mobile/app/src/main/java/pl/dietaudzika/app/di/NetworkModule.kt) konfiguruje klienta API dla ścieżek pod `/api/v1/`. Wyłącza przekierowania i automatyczne ponawianie po awarii połączenia. [AccountSession](../mobile/app/src/main/java/pl/dietaudzika/app/data/AccountSession.kt) odpowiada za tokeny i odnowienie sesji. [Transport sesji](../mobile/app/src/main/java/pl/dietaudzika/app/data/SessionApi.kt) przekazuje klucz idempotencji dla operacji, które go wymagają.

[Repozytorium katalogu](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteCatalogRepository.kt) pobiera publiczne dane bez tokenu, sprawdza powtórzenie kursora i mapuje odpowiedzi Moshi na modele domenowe. [ViewModele](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/CatalogViewModel.kt) udostępniają stan przez StateFlow. [Nawigacja katalogu](../mobile/app/src/main/java/pl/dietaudzika/app/navigation/CatalogNavigation.kt) przekazuje identyfikator diety do widoku szczegółów.

[Główny graf Navigation Compose](../mobile/app/src/main/java/pl/dietaudzika/app/navigation/MainNavigation.kt) używa nazw z `Page` jako tras. Przy zmianie ekranu usuwa poprzednią trasę z aktywnego stosu. Wstecz prowadzi do zapamiętanego miejsca wejścia, np. z dostawy do kalendarza albo do historii. Widoczność tras zależy od stanu sesji, roli i trybu demo. Uprawnienia do operacji sprawdza FastAPI.

[Mapowanie dostaw i wycen](../mobile/app/src/main/java/pl/dietaudzika/app/data/DeliveryMapping.kt) przekształca odpowiedzi API w [modele domenowe](../mobile/app/src/main/java/pl/dietaudzika/app/domain/DeliveryModels.kt). [Repozytorium administracji](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteAdminRepository.kt) zwraca [modele list i raportów](../mobile/app/src/main/java/pl/dietaudzika/app/domain/AdminRepository.kt). Widoki otrzymują dane za pośrednictwem ViewModeli.

Backend wczytuje [ustawienia integracji](../backend/integration_settings.py) przy użyciu Pydantic Settings. [Klient HTTPX](../backend/external_http.py) odrzuca przekierowania i ogranicza rozmiar odpowiedzi do 64 KiB dla Przelewy24 Sandbox i 256 KiB dla geokodera. Poziom logowania HTTPX ograniczono, aby adres dostawy z parametrów URL nie trafiał do komunikatów INFO.

## Formularze, adresy i administracja

[ProfileViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/ProfileViewModel.kt) wiąże stan wysyłki i wynik z bieżącym formularzem. [AddressViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/AddressViewModel.kt) usuwa poprzedni wynik sprawdzenia zasięgu po edycji adresu. [Repozytorium profilu](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteProfileRepository.kt) przekazuje żądania do sesji. Hasła i kody są przekazywane na czas operacji, poza zapisywanym stanem interfejsu.

[AdminViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/AdminViewModel.kt) rozdziela listy, raporty i szczegóły rozwijanej dostawy. [Repozytorium administratora](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteAdminRepository.kt) pobiera strony i zapisuje CSV do dokumentu wskazanego przez użytkownika. Przy eksporcie sprawdza sesję przed odczytem i przed otwarciem pliku. Uprawnienia do danych sprawdza FastAPI.

## Zakup, zmiany dostaw i płatności

[CheckoutViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/CheckoutViewModel.kt) przechowuje stan pobierania terminów i wyceny. [Repozytorium zakupu](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteCheckoutRepository.kt) pobiera dostępność z FastAPI i przed wyceną sprawdza listę dat w API. [ChangeQuoteViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/ChangeQuoteViewModel.kt) porównuje identyfikatory i wersje dni w odpowiedzi z wyborem użytkownika. Przy niezgodności odrzuca wycenę.

[SettlementViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/SettlementViewModel.kt) obsługuje szczegóły dostaw, potwierdzenia oraz odczyt rozliczenia. [Repozytorium rozliczeń](../mobile/app/src/main/java/pl/dietaudzika/app/data/RemoteSettlementRepository.kt) wysyła identyfikator wyceny jako `quote_id` oraz `Idempotency-Key`. Przy zmianie jednego dnia aplikacja zapisuje rodzaj operacji i identyfikator wyceny w pamięci prywatnej pod kluczem środowiska, zamówienia i dnia. Po ponownym otwarciu dostępnych dla użytkownika szczegółów tego dnia może odzyskać wynik tym samym żądaniem. Serwer sprawdza właściciela, operację i zgodność identyfikatorów w [obsłudze zmian](../backend/change_settlement.py).

[PaymentViewModel](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/PaymentViewModel.kt) oddziela utworzenie i anulowanie próby od odczytu statusu. Ekran sprawdza oczekującą płatność co osiem sekund, gdy jest aktywny. Po błędzie odczytu umożliwia ręczne ponowienie. [Ekran płatności](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/SandboxPayment.kt) otwiera wyłącznie adres transakcji HTTPS w domenie sandbox Przelewy24. Sam powrót z przeglądarki nie zmienia statusu zamówienia.

## Przepływ danych

```mermaid
flowchart LR
  D[Wariant i terminy] --> Q[Wycena]
  A[Zweryfikowany adres] --> Q
  B[Polityka cen i saldo] --> Q
  Q --> V{Ponowna kontrola}
  V -->|Konflikt| Q
  V -->|Zgodne| O[Zamówienie i kopie porcji]
  O --> F{Pozostała kwota}
  F -->|Zero| X[Aktywacja]
  F -->|Dodatnia| P[Weryfikacja P24]
  P -->|Potwierdzona na czas| X
  P -->|Spóźniona| R[REVIEW]
  X --> Z[Zmiany i zwroty]
  Z --> L[Historia i portfel]
  X --> M[Opłacone dni i włączone porcje]
  Z --> M
  M --> K[Raport kuchni i CSV]
```

Wycena jest czasowa. Powtórzenie identycznego potwierdzenia z tym samym kluczem pozwala odzyskać wynik po przerwaniu połączenia. Wersja dnia chroni przed nadpisaniem nowszej modyfikacji. Raport zakupów używa pierwotnego wariantu, a kuchnia bieżących porcji. Dlatego zmiana jednej diety może zmienić składniki bez zmiany rankingu sprzedaży.

## Rozmieszczenie usług

```mermaid
flowchart TB
  subgraph Lokalnie
    EM[Emulator] -->|10.0.2.2 port 8000| API[api]
    I[init] --> PG[(db)]
    API --> PG
    W[worker] --> PG
    W --> MP[Mailpit]
  end
  subgraph Render
    WEB[Web Service] --> SQL[(Prywatny PostgreSQL)]
    BG[Background Worker] --> SQL
    PRE[Inicjalizacja przed wdrożeniem] --> SQL
  end
  GH[GitHub Actions] -->|Po CI| WEB
  GH -->|Ten sam commit| BG
  TEL[Android z adresem demo] -->|HTTPS| WEB
```

To dwa osobne środowiska. [Compose](../compose.yaml) uruchamia lokalną bazę i skrzynkę. [Blueprint](../render.yaml) opisuje docelowe demo. Przygotowanie konfiguracji nie dowodzi wykonania wdrożenia. Android jest budowany osobno. [Wdrożenie i procedura wycofania](deployment/render.md).

## Usługi zewnętrzne

```mermaid
flowchart LR
  API[FastAPI] -->|Wyszukiwanie adresu| GEO[Prywatny Nominatim]
  GEO -->|Współrzędne| API
  API -->|Rejestracja i weryfikacja| P[Przelewy24 Sandbox]
  P -->|Powiadomienie HTTPS| API
  TEL[Przeglądarka klienta] -->|Sesja operatora| P
  P -->|Powrót użytkownika| TEL
  W[Worker] -->|SMTP| S[Mailpit lub serwer pocztowy]
  S -->|Link lub kod| TEL
  TEL -->|Akcja użytkownika| API
```

Brak geokodera blokuje weryfikację nowego adresu. Brak danych sprzedawcy blokuje płatność sandbox. Do pokazania wcześniej zapisanych dostaw można użyć lokalnego importu. Sekrety operatora i poczty pozostają po stronie serwera. [Przebiegi operacji](sekwencje.md) · [Konfiguracja usług](api/uruchomienie.md)
