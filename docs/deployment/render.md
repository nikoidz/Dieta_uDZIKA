# Środowisko demonstracyjne na Render

[Plik render.yaml](../../render.yaml) definiuje publiczne API, jeden stale działający worker i PostgreSQL 17 we Frankfurcie. Obie usługi korzystają z obrazu budowanego z repozytorium i łączą się z bazą przez sieć prywatną. API używa portu 8000, a Render obsługuje HTTPS pod przydzielonym adresem. [Specyfikacja Blueprint](https://render.com/docs/blueprint-spec) · [Połączenia z bazą](https://render.com/docs/postgresql-creating-connecting)

## Koszt i pierwsze wdrożenie

Według cennika sprawdzonego 8 grudnia 2026 r. ciągła praca tej konfiguracji kosztuje orientacyjnie **20,30 USD miesięcznie**. API i worker kosztują po 7 USD, PostgreSQL 6 USD, a 1 GB dysku bazy 0,30 USD. Do kwoty mogą dojść opłaty za plan obszaru roboczego, dodatkowe użycie i usługi zewnętrzne. Przed utworzeniem zasobów właściciel potwierdza koszt w podglądzie Render. [Cennik Render](https://render.com/pricing)

1. W panelu Render wybierz **New → Blueprint** i wskaż repozytorium Git z projektem oraz gałąź zawierającą `render.yaml`. Katalogiem budowania jest katalog główny repozytorium, ponieważ obraz zawiera też kontrakt OpenAPI i grafiki diet.
2. Sprawdź w podglądzie dwie usługi, bazę, region i ceny. Po akceptacji uruchom wdrożenie. Platforma nada API adres HTTPS, wygeneruje klucz podpisu i przekaże obu usługom wewnętrzny adres bazy. Lista dozwolonych publicznych adresów IP bazy jest pusta.
3. Przed uruchomieniem każdej nowej wersji API lub workera polecenie `python initialize.py` stosuje migracje Alembic i importuje katalog. Jedna transakcja i wspólna blokada PostgreSQL pozwalają uruchomić obie usługi równolegle. Błąd inicjalizacji zatrzymuje wdrożenie danej usługi. [Etapy wdrożenia Render](https://render.com/docs/deploys)
4. W panelu API skopiuj rzeczywisty publiczny adres. Punkt `/health/ready` powinien zwrócić `{"status":"ready"}` po odczycie katalogu i polityki cenowej. Worker ma osobny dziennik w panelu. Nowe wersje można wdrażać ręcznie z tego samego commita do obu usług do czasu podłączenia pipeline’u.

## GitHub Actions dla backendu

[Workflow Backend CI/CD](../../.github/workflows/backend-ci-cd.yml) działa na pull requestach i pushach dotyczących backendu, kontraktu API lub konfiguracji wdrożenia. Można go także uruchomić z zakładki **Actions → Backend CI/CD → Run workflow**. Zmiany tylko w aplikacji mobilnej pomijają pipeline. Ilustracje współdzielone z Androidem wchodzą do obrazu przy kolejnym buildzie backendu.

CI korzysta z Pythona 3.12 i tymczasowego PostgreSQL 17 na runnerze GitHuba. Po analizie Ruff sprawdza specyfikację OpenAPI i przykładową wymianę danych, a następnie uruchamia osobno testy jednostkowe i integracyjne. Podczas testów integracyjnych porównuje zaobserwowane odpowiedzi JSON z kontraktem. Testy korzystające z fixture `database`, również pośrednio przez klienta API, otrzymują znacznik `integration`. Raporty JUnit oraz XML pokrycia są dostępne w artefakcie `backend-reports-*`. Na bazie runnera CI wykonuje migracje do najnowszej rewizji, wycofuje je do początku i ponownie stosuje. Ostatnim krokiem CI jest budowa obrazu.

Po pierwszym wdrożeniu Blueprint na Render skonfiguruj w GitHubie ochronę domyślnej gałęzi repozytorium i środowisko **demo** w **Settings → Environments**. W regułach wdrożeń tego środowiska wybierz gałąź domyślną. Wstaw do środowiska następujące wartości.

| Rodzaj | Nazwa | Wartość |
|---|---|---|
| Secret | `RENDER_API_KEY` | Klucz Render z dostępem do uruchamiania wdrożeń i odczytu ich statusu dla obu usług. |
| Variable | `RENDER_API_SERVICE_ID` | Identyfikator `srv-…` publicznego API z Render. |
| Variable | `RENDER_WORKER_SERVICE_ID` | Identyfikator `srv-…` workera. |
| Variable | `DEMO_API_ORIGIN` | Publiczny adres HTTPS tego API, bez ścieżki i końcowego ukośnika. |

CD wymaga udanego CI i pushu lub ręcznego uruchomienia na chronionej gałęzi domyślnej. Wdrożenia wykonują się pojedynczo. Po wejściu do kolejki CD ponownie sprawdza aktualność zmian backendu. Render buduje z podanego SHA, wykonuje migracje i aktualizuje najpierw API, a potem worker. Pipeline czeka na zakończenie każdego wdrożenia i sprawdza odpowiedź JSON publicznego `/health/ready`. Podsumowanie przebiegu zawiera SHA oraz informację, które kroki zakończono. [Wdrażanie konkretnego commita przez Render CLI](https://render.com/docs/cli#deploys-create-service_id)

### Wycofanie nieudanego wdrożenia

1. Sprawdź podsumowanie GitHub Actions i historię **Deploys** obu usług. Zanotuj ostatni wspólny SHA, dla którego API i worker działały poprawnie. Przy błędzie workera API może już korzystać z nowej wersji.
2. Sprawdź zgodność poprzedniego kodu z aktualnym schematem. Migracje wdrożeniowe powinny umożliwiać współpracę nowej i poprzedniej wersji w trakcie aktualizacji. Jeśli poprzednia wersja wymagałaby utraty danych lub cofnięcia nieodwracalnej migracji, przygotuj poprawkę do przodu. Przed zmianami wymagającymi odtworzenia bazy uzgodnij okno i punkt przywracania.
3. Dla każdej usługi, która zmieniła wersję, wybierz w Render poprzednie udane wdrożenie ze wspólnym SHA i **Rollback**. Sprawdź publiczny `/health/ready`, status workera i jego kolejny przebieg. Wycofanie kodu pozostawia bazę na jej aktualnej rewizji. Następnie wprowadź poprawkę lub revert do Git przez pull request, aby kolejny przebieg CI/CD wdrożył właściwy kod. [Wycofywanie wdrożeń w Render](https://render.com/docs/rollbacks)

## Konfiguracja integracji

Konto Przelewy24 Sandbox można przygotować przed publikacją kodu i wdrożeniem Render. Operator wymaga konta sprzedawcy i akceptacji umowy przez właściciela. Po aktywacji środowiska testowego użyj kluczy z panelu Sandbox. Publiczny adres HTTPS jest potrzebny podczas próby odbioru powiadomienia o płatności. [Aktywacja środowiska testowego Przelewy24](https://www.przelewy24.pl/centrum-pomocy/wsparcie-techniczne-api/jak-zalozyc-srodowisko-testowe)

Ustaw wartości w zakładce **Environment** odpowiedniej usługi i zastosuj je przez ponowne wdrożenie. Publiczny adres API trafia do obu usług jako `PUBLIC_BASE_URL`. Render odczytuje go z wbudowanej zmiennej `RENDER_EXTERNAL_URL` usługi WWW. [Zmienne środowiskowe Render](https://render.com/docs/environment-variables)

| Usługa | Zmienne | Zastosowanie |
|---|---|---|
| Worker | `SMTP_HOST`, `SMTP_FROM`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Wprowadź host operatora poczty, zatwierdzonego nadawcę i dane logowania. Blueprint ustawia STARTTLS na porcie 587. Uzupełnij pocztę przed pierwszą rejestracją konta. |
| API | `P24_MERCHANT_ID`, `P24_POS_ID`, `P24_API_KEY`, `P24_CRC_KEY` | Podaj dane konta Przelewy24 Sandbox. Callback to `POST /api/v1/payments/przelewy24/callback` pod publicznym adresem API, a ścieżka powrotu użytkownika to `/platnosc/powrot`. |
| API | `GEOCODER_GUS_ENABLED` lub `GEOCODER_SEARCH_URL`, opcjonalnie `GEOCODER_USER_AGENT` | Ustaw `GEOCODER_GUS_ENABLED=1` dla API GUS lub podaj adres HTTPS zasobu `/search` własnej instancji Nominatim z danymi Polski. [Konfiguracja adresów](../api/uruchomienie.md#adresy-i-zasięg-dostaw) |
| API | `ANDROID_APP_CERT_SHA256` | Podaj odcisk SHA-256 certyfikatu podpisującego instalowany APK. API publikuje powiązanie w `/.well-known/assetlinks.json`. |

Opcjonalne pierwsze konto administratora utwórz z interaktywnej powłoki usługi API poleceniem `python bootstrap_admin.py`. Skrypt pobiera hasło bez wyświetlania. Inicjalizacja środowiska importuje katalog potrzebny do pracy aplikacji.

## Płatność testowa na publicznym demo

W środowisku pokazowym ustaw `PUBLIC_BASE_URL` na adres HTTPS usługi i dodaj `HOSTED_DEMO_PAYMENTS=1` w **Environment**. Tryb jest dostępny przy pustej konfiguracji konta Przelewy24. Rozliczenia są oznaczone `DEMO`, a ekran prosi o użycie wyłącznie fikcyjnych danych. Do testów operatora usuń `HOSTED_DEMO_PAYMENTS` i uzupełnij ustawienia Przelewy24 Sandbox.

Z APK połączonego z tym samym hostem utwórz zamówienie z kwotą do zapłaty. Po otwarciu strony z kwotą wybierz **Anuluj próbę** i wróć do zamówienia. Rozpocznij nową próbę, wybierz kartę albo BLIK i wpisz fikcyjne dane, np. kod `123456`. Formularz sprawdza ich format w przeglądarce. Po wybraniu **Zatwierdź płatność** do serwera trafia tylko decyzja, bez wartości wpisanych w pola. Wybierz **Wróć do aplikacji** i sprawdź, czy zamówienie jest aktywne.

## Połączenie Androida

W Android Studio otwórz katalog `mobile`. Aby zbudować APK dla zdalnego demo na Windows, poniższe polecenia wykonaj z głównego katalogu repozytorium. Podaj publiczny adres HTTPS z panelu API, bez ścieżki `/api/v1`.

```powershell
$demoOrigin = Read-Host "Adres HTTPS usługi API"
Push-Location mobile
try {
    .\gradlew.bat "-PdietaApiOrigin=$demoOrigin" :app:assembleDebug
} finally {
    Pop-Location
}
```

Wynikiem jest `mobile/app/build/outputs/apk/debug/app-debug.apk`. Parametr ustawia serwer dla zapytań i host linków obsługiwanych przez aplikację. Lokalny wariant debug bez parametru nadal korzysta z emulatorowego adresu `10.0.2.2`.

Odcisk do `ANDROID_APP_CERT_SHA256` odczytaj z pliku APK przeznaczonego do instalacji poleceniem `apksigner verify --print-certs` z Android SDK Build Tools. Po zmianie podpisu aplikacji odczytaj odcisk ponownie.
