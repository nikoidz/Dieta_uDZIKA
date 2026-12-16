# Dieta Udzika na nowym komputerze

Rozpakuj całe archiwum do nowego, krótkiego katalogu. Otwórz folder **PIECZONKA** w Codex na drugim koncie. Folder powinien zawierać ten plik, `AGENTS.md`, `MASTERPROMPTtuim.docx`, `.env.example` i katalogi `backend`, `mobile`, `docs`, `.github`. Do Android Studio otwórz osobno podkatalog `mobile`.

**Pierwsze polecenie dla Codexa**

> Przeczytaj AGENTS.md, START_TUTAJ.md i PRZEKAZANIE_CODEX.md. Sprawdź narzędzia na tym komputerze. Przygotuj lokalne środowisko zgodnie z poniższą instrukcją, potwierdź gotowość API i uruchom klienta na emulatorze. Potem wykonuj kolejne zadania z PRZEKAZANIE_CODEX.md. Zachowaj istniejące pliki i rozróżniaj wyniki historyczne od nowych. Nie publikuj projektu ani nie uruchamiaj płatnych usług bez mojej zgody.

## 1. Przygotowanie

- Potrzebny jest internet do pobrania obrazów i zależności. Przygotuj Git, Python 3.12, działający Docker z Compose i kontenerami Linux, Android Studio, Android SDK Platform 37, Build Tools 36.0.0, Platform Tools i emulator. Do lokalnej bazy i skrzynki Mailpit wystarczy Docker.
- [Konfiguracja Gradle](mobile/gradle/gradle-daemon-jvm.properties) wskazuje **JDK 25** dla procesu Gradle. Możesz użyć JBR 25 z Android Studio lub zainstalować osobny JDK 25. Kod Androida jest ustawiony na Java 17. Gradle Wrapper 9.3.1 znajduje się w projekcie.
- Polecenia poniżej zakładają Windows i PowerShell w katalogu PIECZONKA. Na macOS lub Linux użyj `python3.12` zamiast `py -3.12`, `.venv/bin/python` zamiast `.venv\Scripts\python.exe` i `./gradlew` zamiast `.\gradlew.bat`. Po rozpakowaniu w razie potrzeby wykonaj `chmod +x mobile/gradlew`.

## 2. Nowa konfiguracja lokalna

Użyj poniższych poleceń w nowej kopii. Jeśli na komputerze są już woluminy tego projektu, najpierw sprawdź ich pochodzenie. Istniejąca baza wymaga dotychczasowego hasła. Nie usuwaj woluminów. Skrypt tworzy plik `.env` wyłącznie wtedy, gdy jeszcze go nie ma.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe docs/api/verify_contract.py
.\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; p=Path('.env'); cfg=Path('.env.example').read_text(encoding='utf-8').replace('POSTGRES_PASSWORD=', 'POSTGRES_PASSWORD='+secrets.token_hex(32), 1).replace('ACCESS_TOKEN_SECRET=', 'ACCESS_TOKEN_SECRET='+secrets.token_urlsafe(48), 1); p.exists() or p.open('x',encoding='utf-8').write(cfg)"
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
```

W razie błędu zatrzymaj się na danym kroku. Po uruchomieniu poczekaj na zakończenie usługi `init` kodem 0 i gotowość `db`, `api`, `worker` i `mailpit`. Sprawdź [gotowość API](http://127.0.0.1:8000/health/ready) i [Mailpit](http://127.0.0.1:8025). Oczekiwana odpowiedź API to `{"status":"ready"}`. W razie problemów sprawdź `docker compose logs init api worker`. Zachowaj `.env` tylko lokalnie.

Do pokazu włącz w lokalnym `.env` ustawienia `LOCAL_DEMO_PAYMENTS=1` i `LOCAL_DEMO_GEOCODER=1`, a potem wykonaj `docker compose up -d --wait`. Pierwsza opcja uruchamia płatności bez pobierania środków, druga pozwala sprawdzać przykładowe adresy. Rzeczywiste adresy można dodatkowo sprawdzać przez GUS po ustawieniu `GEOCODER_GUS_ENABLED=1`. [Adresy i zasięg](docs/api/uruchomienie.md#adresy-i-zasięg-dostaw)

## 3. Aplikacja i konta testowe

1. Wykonaj `docker compose exec api python demo.py --presentation`, aby utworzyć fikcyjne zamówienia, punkty i konto pokazowe. Administratora możesz utworzyć przez `docker compose exec api python bootstrap_admin.py`.
2. W Android Studio zsynchronizuj Gradle, uruchom emulator i moduł `app` w wariancie debug. Android Studio utworzy własne `mobile/local.properties`. Domyślny serwer emulatora to `http://10.0.2.2:8000`. Przyznaj dostęp do sieci lokalnej, jeżeli aplikacja o niego poprosi.
3. Wybierz **Zaloguj się → Nie pamiętasz hasła?** dla `pokaz@dietaudzika.test`. Na komputerze otwórz link otrzymany w Mailpit, ustaw nowe hasło i zaloguj się w aplikacji. Sprawdź historię i portfel. [Opis konta pokazowego](docs/database/uruchomienie.md#konto-pokazowe-w-androidzie)
4. Do późniejszych testów użyj [instrukcji odbioru](docs/testy.md). Testy backendu można uruchomić przez `.\.venv\Scripts\python.exe -m pytest -q backend/tests --postgres-container`. Przed odbiorem Androida przez `mobile/acceptance/run_local.py` zatrzymaj lokalne API przez `docker compose stop api`, aby zwolnić port 8000. Ustaw `ANDROID_SERIAL` według `adb devices`. Po zakończeniu wznów API przez `docker compose start api`.

## 4. Zakres przeniesienia

To kopia źródeł do dalszej pracy na świeżej bazie. Archiwum nie zawiera poprzednich kont i zamówień z lokalnego PostgreSQL, poczty, haseł, kluczy podpisu, środowiska Pythona, APK, katalogów kompilacji, surowych raportów ani historii rozmowy. Opis prac i wcześniejszych wyników znajduje się w [statusie](IMPLEMENTATION_STATUS.md) i [instrukcji przekazania](PRZEKAZANIE_CODEX.md). Pierwotne repozytorium nie miało commitów ani adresu zdalnego. W rozpakowanej kopii można zainicjalizować Git lokalnie.

Publiczne wdrożenie i integracje wymagają konfiguracji opisanej w instrukcji. Geokodowanie rzeczywistych adresów obsługuje API GUS lub własny Nominatim. Przelewy24 działa w trybie Sandbox po konfiguracji konta testowego. Przy próbach App Links na nowym komputerze dopasuj odcisk certyfikatu do zainstalowanego APK. [Konfiguracja integracji](docs/deployment/render.md)
