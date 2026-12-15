# Baza danych i odczyt raportów

[ERD w DBML](../../database/diagrams/dieta-udzika.dbml) zawiera kolumny, klucze i powiązania. [Migracje](../../backend/migrations/versions) są źródłem definicji fizycznych. Diagram poniżej pokazuje ścieżkę od klienta do rozliczenia pojedynczej porcji.

```mermaid
erDiagram
  users ||--o{ addresses : posiada
  users ||--o{ order_quotes : otrzymuje
  order_quotes ||--o| orders : zatwierdzenie
  orders ||--|{ order_days : zawiera
  diet_variants ||--o{ order_days : wariant
  order_days ||--|{ order_day_meals : porcje
  orders ||--o{ order_modifications : zmiany
  order_modifications ||--|{ modification_days : obejmuje
  order_days ||--o{ modification_days : dotyczy
  order_day_meals ||--o{ meal_funding : finansowanie
  payments o|--o{ meal_funding : pieniadze
  loyalty_point_allocations o|--o{ meal_funding : punkty
  users ||--o| loyalty_wallets : posiada
  loyalty_wallets ||--o{ loyalty_point_lots : partie
  loyalty_point_lots ||--o{ loyalty_transactions : wpisy
  loyalty_point_lots ||--o{ loyalty_point_allocations : udzialy
  loyalty_reservations ||--|{ loyalty_point_allocations : blokuje
```

## Słownik tabel

Kluczem głównym tabel aplikacji jest UUID w kolumnie `id`, z dwoma wyjątkami opisanymi poniżej. Alembic prowadzi dodatkową tabelę techniczną `alembic_version` z numerem rewizji. Każdy wiersz tabeli łączącej wskazuje obie strony relacji. Klucze obce opisuje [schemat SQL](../../backend/migrations/versions/0001_schema.sql).

| Konto i zasięg | Odpowiedzialność |
|---|---|
| users | Tożsamość, rola, skrót hasła, weryfikacja i stan usunięcia. |
| auth_rate_limits | Licznik żądań w oknie czasowym. Kluczem jest bucket. |
| refresh_tokens | Powiązanie sesji użytkownika z rodziną rotowanych tokenów. |
| email_verification_tokens | Ważność i jednorazowe wykorzystanie aktywacji konta. |
| password_reset_tokens | Skrót i stan wykorzystania linku odzyskiwania hasła. |
| email_change_tokens | Zmiana loginu z dotychczasowego adresu na nowy. |
| delivery_regions | Punkty odniesienia i promienie dostaw. |
| geocoding_cache | Czasowy wynik wyszukiwania po skrócie zapytania i dostawcy. |
| addresses | Adresy właściciela, instrukcje, weryfikacja, region i archiwizacja. |

| Katalog | Odpowiedzialność |
|---|---|
| pricing_policy | Reguły JSONB z datą wejścia w życie. Kluczem jest version. |
| diets | Oferta bazowa, cena, opis, zdjęcie i reguły żywieniowe. |
| diet_variants | Dopuszczalna kaloryczność danej diety. |
| ingredients | Wartości na 100 g, klasyfikacja i ewentualna masa sztuki. |
| allergens | Słownik oznaczeń alergenów. |
| ingredient_allergens | Związek wiele do wielu między produktem a alergenem. |
| meals | Receptura, kategoria i dostępność posiłku. |
| meal_ingredients | Skład receptury, gramatura i granice skalowania. |
| meal_diets | Diety dopuszczające recepturę. |
| menu_cycles | Wersja, ziarno, zakres obowiązywania i data odniesienia. |
| daily_menus | Dzień cyklu dla danej diety i wersji. |
| daily_menu_meals | Receptura przypisana do miejsca w jadłospisie dnia. |

| Zakupy i płatności | Odpowiedzialność |
|---|---|
| order_quotes | Wybory klienta, adres, rabat, cena i ważność propozycji. |
| orders | Jednorazowe użycie wyceny, pierwotny zakup, status i czas opłacenia. |
| order_days | Termin, wersja, wariant i rozliczona wartość dostawy. |
| order_day_meals | Zamówione porcje, stan włączenia, wartości i skład. |
| order_modifications | Cel, stan, wycena i rozliczenie zmiany jednego lub wielu dni. |
| modification_days | Połączenie zmiany z dniem i jego oczekiwaną wersją. |
| order_change_history | Stan przed i po zastosowaniu zmiany wraz z rozliczeniem i wykonawcą. |
| payments | Próba zapłaty za zakup albo dopłatę. |
| payment_events | Deduplikacja zdarzeń operatora i wynik przetwarzania. |
| meal_funding | Kwota finansowania porcji z jednej płatności albo jednej alokacji, z licznikiem zwrotów. |
| discount_tokens | Właściciel, zamówienie źródłowe, rezerwacja i zużycie promocji. |

| Punkty i obsługa systemu | Odpowiedzialność |
|---|---|
| loyalty_wallets | Jeden portfel użytkownika, blokowany podczas rozliczenia. |
| loyalty_point_lots | Partia z kwotą początkową i dniem utraty ważności. |
| loyalty_transactions | Zmiana salda partii ze znakiem i unikatowym kluczem zdarzenia. |
| loyalty_reservations | Czasowa blokada środków na zakup albo zmianę. |
| loyalty_point_allocations | Rozdział rezerwacji na partie i odwołanie do wydania. |
| notification_outbox | Kolejka treści do wysłania i termin ponowienia. |
| email_notifications | Historia prób doręczenia wiadomości kolejki. |
| scheduled_job_runs | Okres, dzierżawa i wynik przebiegu zadania. |
| audit_logs | Powiązanie wykonawcy, operacji, obiektu i żądania. |
| idempotency_keys | Klucz klienta w zakresie użytkownika i operacji, skrót treści i odpowiedź na ponowienie. |

## Indeksy i kopie danych

Indeksy po użytkowniku i dacie przyspieszają historię zamówień, wyszukiwanie tokenów i ofert. Para daty dostawy i stanu obsługuje dzienny plan kuchni. Stan i termin obsługują wygasanie rezerwacji, zamówień i zmian oraz ponawianie wysyłki. Kolejność portfel, koniec ważności i czas przyznania wspiera FEFO. Indeksy po identyfikatorach dnia, modyfikacji, płatności i partii przyspieszają odtwarzanie historii. [Indeksy warunkowe](../../backend/migrations/versions/0001_constraints.sql) ograniczają m.in. liczbę aktywnych kont z tym samym e-mailem, adresów domyślnych i prób płatności w stanie PENDING lub VERIFIED dla jednego celu.

Wycena zapisuje reguły rozliczenia w `price_snapshot`. Zakup utrwala adres, nazwę diety i odżywianie dnia oraz nazwy, skład, alergeny, masy i wartości porcji. Zmiana książki adresowej lub przepisu nie przelicza historii. Propozycja przechowuje stan dotychczasowy i proponowany. Po zatwierdzeniu rośnie wersja dnia i powstaje wpis historii. Wyjątkiem od ochrony historii jest usunięcie danych adresowych po zamknięciu konta. [Niezmienniki i stany](model.md).

## Kolejność migracji

| Rewizja | Zmiana |
|---|---|
| 0001 | Tabele, klucze, ograniczenia i ochrona zapisów finansowych. |
| 0002 | Polityka cenowa i kontrola salda partii oraz przynależności dni. |
| 0003 | Powiązania i kontrola finansowania porcji. |
| 0004 | Akceptacja zasad demo i liczniki żądań. |
| 0005 | Data zmiany hasła. |
| 0006 | Obsługa zmiany e-maila i poprzedniego loginu. |
| 0007 | Ograniczona anonimizacja historii. |
| 0008 | Większa precyzja współrzędnych w pamięci geokodera. |
| 0009 | Adres przekierowania do sandboxa. |
| 0010 | Możliwość wykazania osobnych dopłat i zwrotów w jednej grupie. |
| 0011 | Przelicznik masy jaja w danych kuchni. |

[Przygotowanie bazy](uruchomienie.md) · [11 zapytań do DBeavera](raporty.sql). Wybierz lokalną bazę z danymi pokazowymi i zaznacz jedno zapytanie od SELECT lub WITH do średnika. Zapytania 8 i 9 rozróżniają dostępność i saldo księgowe. Zapytania 4 i 10 rozróżniają bieżącą produkcję i pierwotny zakup.
