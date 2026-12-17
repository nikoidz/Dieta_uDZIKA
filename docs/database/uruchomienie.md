# Lokalna baza Diety Udzika

PostgreSQL działa w usłudze Compose `db`. Dane przechowuje wolumin `dieta-udzika_pgdata`. W DBeaver wybierz PostgreSQL, host `127.0.0.1`, port `55432`, bazę `dieta_udzika` i użytkownika `dieta`. Hasło znajduje się w lokalnym pliku `.env`. Polecenia poniżej wykonuje się w PowerShell z katalogu głównego projektu.

## Pierwsze uruchomienie

Wymagane są działający Docker z Compose i Python 3.12. Przy pierwszej konfiguracji wygeneruj hasło. Przy wznowieniu pracy ten fragment zachowuje istniejącą konfigurację.

```powershell
if (-not (Test-Path .env)) {
    py -3.12 -c "import secrets; open('.env','x').write('POSTGRES_PASSWORD='+secrets.token_hex(32))"
}
docker compose up -d --wait db
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python backend/catalog.py
```

W środowisku utworzonym za pomocą `uv` zależności instaluje również `uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt`. Po zatrzymaniu kontenera polecenie `docker compose up -d --wait db` wznawia pracę z zapisaną bazą. Hasło musi odpowiadać hasłu użytemu przy tworzeniu woluminu.

## Co zawiera katalog

Osiem diet ma po siedem wariantów od 1000 do 2500 kcal. Katalog zawiera 58 składników, 14 alergenów i 200 receptur. Każda receptura ma inny zestaw składników, gramaturę bazową i kategorię. Opis zawiera skład, a ilustrację receptura dziedziczy po diecie. Wartości odżywcze są przykładowymi danymi na 100 g. Kalorie, makroskładniki oraz alergeny porcji wynikają ze składników.

W pierwszym cyklu zapisano 28 dni dla każdej diety. Każdy dzień zawiera pięć kategorii w stałej kolejności. Źródłowe receptury, gramatury i dodatki można przejrzeć w [katalogu CSV](../../backend/data). Test sprawdza zgodność produktów ze zdefiniowanymi wykluczeniami. Dla 28 dni Silnego Dzika sprawdza minimum 25% energii z białka, licząc 4 kcal na gram. Dla Keto Dzika sprawdza maksymalnie 30 g węglowodanów przyswajalnych przy najwyższym wariancie i proporcjach energii 25/10/35/10/20. Skalowanie uwzględnia składniki stałe i ograniczenia masy. Spójność cyklu kontroluje [worker](../../backend/worker.py).

W tabeli `pricing_policy` są progi rabatowe, podział ceny dnia, dopłata za kaloryczność i roczna ważność punktów. Zasięg dostawy opisuje 18 punktów o promieniu 20 km. Nazwy i współrzędne miast sprawdzono w danych GeoNames z pakietu geonamescache 3.0.2. Kolumna `geonames_id` w pliku źródłowym pozwala odszukać konkretny rekord. [GeoNames, dane na licencji CC BY 4.0](https://www.geonames.org/export/) · [Miasta referencyjne](../../backend/data/regions.csv)

## Przykłady i administrator

```powershell
.\.venv\Scripts\python backend/demo.py
.\.venv\Scripts\python backend/bootstrap_admin.py
```

Pierwsze polecenie dodaje do lokalnej bazy dwóch fikcyjnych klientów i trzy przykładowe zakupy. Konta klientów mają zablokowane hasła. Płatności mają identyfikator dostawcy `DEMO`. Ponowny import zachowuje dane i daty pierwszego importu. Drugie polecenie jest opcjonalne. Pyta o dane administratora i pobiera niewidoczne hasło z konsoli. Hasło jest zapisywane jako skrót Argon2id.

## Konto pokazowe w Androidzie

Jeśli chcesz osobno pokazać zamykanie dostaw, wygaśnięcie punktów i przygotowanie oferty, przed pierwszym importem wybierz [wariant z ręcznym uruchamianiem zadań](../prezentacja.md#wariant-z-ręcznym-uruchamianiem-zadań).

Zestaw prezentacyjny działa z lokalnym PostgreSQL i Mailpit. Daty dostaw zależą od dnia pierwszego importu według czasu w Warszawie. Przygotuj zestaw w dniu pokazu. Po [uruchomieniu Compose](../api/uruchomienie.md#uruchomienie-w-docker-compose) wykonaj w katalogu projektu poniższe polecenie.

```powershell
docker compose exec api python demo.py --presentation
```

Przy uruchamianiu Pythona bezpośrednio na komputerze użyj `.\.venv\Scripts\python backend/demo.py --presentation`. Import obejmuje zestaw podstawowy i konto **Ola Pokazowa** z fikcyjnym adresem dostawy w Warszawie. Można w ten sposób rozszerzyć także bazę ze starszym zestawem. Ponowienie zachowuje daty, hasło, zmiany zamówień oraz stan portfela. Usunięcie konta z poziomu aplikacji jest trwałe.

1. W lokalnym wariancie Androida wybierz **Zaloguj się → Nie pamiętasz hasła?** i wpisz `pokaz@dietaudzika.test`.
2. Na komputerze otwórz [Mailpit](http://127.0.0.1:8025). Wybierz wiadomość o resetowaniu hasła, otwórz link i ustaw własne hasło o długości co najmniej 12 znaków. Kolejkę poczty obsługuje worker.
3. Zaloguj się w Androidzie tym samym adresem i nowym hasłem. Sprawdź **Start**, **Historię zamówień** i **Leśną skarbonkę**. Do prezentacji panelu administratora można utworzyć osobne konto poleceniem `docker compose exec api python bootstrap_admin.py`.

| Zamówienie | Co można pokazać w dniu importu |
|---|---|
| `POKAZ-HIST` | Trzy zakończone dostawy Zielonego Dzika oraz ponowny zakup z historii. |
| `POKAZ-DZIS` | Cztery dni Silnego Dzika od dziś. Ostatni termin przypada za trzy dni, więc worker może wysłać ofertę przedłużenia do Mailpit. |
| `POKAZ-PLAN` | Osiem dni Leśnej Uczty. Pierwszą dostawę anulowano ze zwrotem, a siedem pozostałych terminów można edytować. |

Przy cenach z katalogu startowego portfel powinien pokazać **120 pkt**. Z tego 85 pkt pochodzi z anulowania, a 12 i 23 pkt z dwóch partii salda początkowego wygasających za 7 i 30 dni. Gdy wyliczona rocznica wypada 29 lutego, import przyjmuje 28 lutego. Dodatkowe 5 pkt wygasło wczoraj. Import księguje wygaśnięcie i przygotowuje dwa przypomnienia. Płatności przykładowych zakupów mają oznaczenie `DEMO`. W statystykach klienta suma wpłat P24 Sandbox wynosi początkowo zero.

## Powtórzenie testów

```powershell
.\.venv\Scripts\python -m pytest -q backend/tests
```

Testy tworzą izolowane schematy o losowych nazwach na lokalnym PostgreSQL, stosują i wycofują wszystkie migracje, ponownie je stosują oraz dwukrotnie importują katalog. Po zakończeniu usuwają wyłącznie własne schematy testowe. Publiczny schemat i widoczne w DBeaver przykłady pozostają dostępne.

Test finansowy zakłada dwa równoczesne połączenia. Sprawdza jedno zaksięgowanie obniżki z 72,25 do 55,25 zł, wycofanie nieudanej podwójnej rezerwacji, rozliczenie 17,00 pkt przy nowym zakupie oraz ponowione potwierdzenia płatności i obu anulowań. Osobny przypadek przywraca wygasłe punkty do pierwotnej partii i od razu księguje ich wygaśnięcie. Odbiór na żywo w DBeaver ułatwia zapytanie pokazujące pochodzenie zwrotów.

```sql
SELECT o.order_number, t.kind, t.delta_units / 100.0 AS punkty, l.expires_on
FROM loyalty_transactions t
JOIN loyalty_point_lots l ON l.id = t.lot_id
JOIN orders o ON o.id = t.order_id
ORDER BY t.occurred_at, o.order_number, t.event_key;
```
