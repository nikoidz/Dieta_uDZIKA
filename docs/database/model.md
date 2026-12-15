# Model danych Diety Udzika

Android wysyła wybór klienta. Serwer wycenia go i zapisuje potwierdzone zamówienie. Każda dostawa ma własny identyfikator, wersję, jadłospis, adres i rozliczenie. Dzięki temu dwa zamówienia klienta na ten sam dzień są dwiema dostawami, a zmiana jednej z nich nie wpływa na drugą.

Model logiczny obejmuje 42 tabele aplikacji. Poniższe diagramy pokazują najważniejsze powiązania. [Słownik tabel i opis migracji](slownik.md) · [Zapytania do prezentacji](raporty.sql) · [Model DBML](../../database/diagrams/dieta-udzika.dbml) · [Kontrakt HTTP](../api/openapi.json)

## Od konta do dostawy

```mermaid
erDiagram
    users ||--o{ addresses : zapisuje
    users ||--o{ refresh_tokens : posiada
    users ||--o{ order_quotes : wycenia
    order_quotes ||--o| orders : zatwierdzenie
    users ||--o{ orders : sklada
    orders ||--|{ order_days : obejmuje
    diet_variants ||--o{ order_days : wariant
    daily_menus ||--o{ order_days : zrodlo
    order_days ||--|{ order_day_meals : porcje
    orders ||--o{ order_modifications : zmiany
    order_modifications ||--|{ modification_days : obejmuje
    order_days ||--o{ modification_days : wersja
    order_days ||--o{ order_change_history : historia
```

| Dane | Zasada przechowywania |
|---|---|
| Profil, sesja, adres | Konto może mieć wiele sesji i adresów. Rejestracja nadaje rolę CUSTOMER. Weryfikacja, reset i zmiana e-maila mają osobne jednorazowe tokeny zapisane jako skróty. Refresh token należy do rodziny podlegającej rotacji. |
| Wycena | Wybrany wariant, lista unikalnych dat, opcja weekendów, adres, żądane punkty i przyznana promocja są związane z właścicielem wyceny. Serwer utrwala proponowane ceny, wersję adresu i menu oraz czas wygaśnięcia. Jedna wycena może dać najwyżej jedno zamówienie. |
| Zamówienie | Zawiera pierwotną wartość całego zakupu. Powiązany wariant określa początkową dietę i kaloryczność. Liczba dostaw ustala próg rabatowy na cały okres. |
| Dzień dostawy | Unikalność pary `(order_id, delivery_date)` zapobiega duplikatowi w zamówieniu. Aktualny adres to kopia z chwili zakupu lub zatwierdzenia zmiany. Edycja książki adresowej jej nie nadpisuje. |
| Porcja i historia | Każde z pięciu miejsc w dniu ma stabilny identyfikator. Kopia składników zawiera ich identyfikatory, nazwy i gramy po skalowaniu. Zmiana zapisuje poprzedni i nowy stan, łącznie z danymi historycznymi. Usuniętą porcję oznacza się jako wyłączoną. |
| Statystyki i produkcja | Potwierdzone zakupy liczy się po zamówieniach, kolejne zakupy po ich kolejności u danego klienta. Anulowanie dnia zostawia zakup w historii. Lista kuchenna sumuje zapisane gramy włączonych porcji z opłaconych, nieanulowanych dostaw dla daty. |

## Od przepisu do porcji

```mermaid
erDiagram
    diets ||--|{ diet_variants : kalorycznosci
    diets ||--o{ meal_diets : zgodnosc
    meals ||--o{ meal_diets : receptury
    meals ||--|{ meal_ingredients : sklad
    ingredients ||--o{ meal_ingredients : gramatura
    ingredients ||--o{ ingredient_allergens : zawiera
    allergens ||--o{ ingredient_allergens : slownik
    menu_cycles ||--|{ daily_menus : wersjonuje
    diets ||--o{ daily_menus : menu
    daily_menus ||--|{ daily_menu_meals : pozycje
    meals ||--o{ daily_menu_meals : dania
```

Cykl przeznaczony do publikacji musi zawierać 28 dni dla każdej aktywnej diety, po jednym daniu każdej kategorii. Datę mapuje się na pozycję w cyklu względem wspólnej daty referencyjnej. Generator skaluje gramy względem wariantu i zachowuje składniki o stałej gramaturze. Kontrola przed publikacją obejmuje wszystkie 56 wariantów, zgodność składników, alergeny, ograniczenia diety i tolerancję kaloryczności do 2% dla pełnego dnia. Edycja receptur inicjuje nową wersję dla przyszłych zamówień.

## Rozliczenie i pochodzenie punktów

```mermaid
erDiagram
    users ||--|| loyalty_wallets : posiada
    loyalty_wallets ||--o{ loyalty_point_lots : partie
    loyalty_point_lots ||--|{ loyalty_transactions : ksiegowania
    loyalty_wallets ||--o{ loyalty_reservations : rezerwuje
    loyalty_reservations ||--|{ loyalty_point_allocations : podzial
    loyalty_point_lots ||--o{ loyalty_point_allocations : zasila
    orders o|--o{ payments : zakup
    order_modifications o|--o{ payments : doplata
    payments ||--o{ payment_events : potwierdzenia
    order_day_meals ||--o{ meal_funding : pokrycie
    payments o|--o{ meal_funding : pieniadze
    loyalty_point_allocations o|--o{ meal_funding : punkty
```

Wszystkie kwoty mają typ całkowity. **1 grosz = 1 jednostka = 0,01 pkt**. Wartość po rabacie obejmuje część opłaconą punktami i część pieniężną. Koszt dostawy jest wliczony. Próg ilościowy zależy od liczby faktycznie zamówionych dni. Z rabatu ilościowego i 10% za przedłużenie wygrywa wyższy. Przy remisie stosuje się rabat ilościowy i zachowuje token. Wykorzystana promocja jest rezerwowana przy zamówieniu i zużywana dopiero po zapłacie.

1. **Podział zakupu.** Serwer liczy rabat od całego zamówienia z zaokrągleniem do najbliższego grosza, z połówkami w górę. Wartość netto rozdziela proporcjonalnie między dni, następnie między pięć posiłków według udziałów 25%, 10%, 35%, 10%, 20%. Na obu poziomach bierze całkowitą część wyniku, a pozostałe grosze przyznaje według największej reszty. Remis rozstrzyga wcześniejsza data lub kolejność posiłku.
2. **Wydanie punktów.** Przy zatwierdzeniu zamówienia serwer blokuje portfel i wybiera ważne partie kolejno według daty wygaśnięcia, daty przyznania i UUID. Rezerwacja zmniejsza saldo dostępne. Po zapłacie powstaje wpis SPEND i rezerwacja przechodzi do CONSUMED. Przy całkowitej zapłacie punktami operacja kończy się w jednej transakcji. Przy braku punktów względem zaakceptowanej wyceny klient otrzymuje konflikt i ponawia wycenę.
3. **Źródła finansowania.** Wykorzystane jednostki punktowe dzieli się proporcjonalnie do wartości netto poszczególnych porcji tą samą metodą największych reszt. W obrębie przydziału dzieli się je po partiach FEFO. Różnicę dla każdej porcji pokrywa płatność. Wiersz `meal_funding` wskazuje dokładnie jedno źródło. Jego niewrócona wartość to `funded_units − returned_units`.
4. **Zwrot.** Przy anulowaniu zwraca się pozostałe finansowanie włączonych porcji. Przy obniżce zwraca się różnicę; źródła tej różnicy wybiera się proporcjonalnie z pozostałego finansowania, z deterministycznym rozdziałem reszt. Niewykorzystane finansowanie przypisuje się nowym porcjom według nowych wag. Historyczny podział przed i po zmianie jest częścią zapisu zmiany. Część pieniężna tworzy nową partię GRANT, część punktowa tworzy RESTORE w tej samej partii z pierwotnym terminem. Po terminie wpis RESTORE jest od razu równoważony EXPIRE. Ponowne anulowanie nie tworzy kolejnego wpisu.
5. **Czas.** Partia jest ważna do początku daty `expires_on` w Warszawie. Rok od 29 lutego kończy się 28 lutego kolejnego roku. Saldo dostępne uwzględnia tylko ważne partie, pomniejszone o aktywne rezerwacje. Rezerwacja nie może przeżyć najwcześniej wygasającej objętej nią partii; po tym czasie następuje zwolnienie i wygaśnięcie punktów. Spóźnioną wpłatę rozlicza procedura REVIEW.

## Dozwolone przejścia

| Zasób | Zdarzenia i skutki |
|---|---|
| Konto | UNVERIFIED → ACTIVE po weryfikacji. Usunięcie po ponownym uwierzytelnieniu wymaga uprzedniego rozliczenia otwartych transakcji i dostaw. Następnie DELETED, unieważnienie sesji i anonimizacja danych identyfikujących także w historycznych adresach. |
| Zamówienie | PENDING_PAYMENT → PAID → ACTIVE po potwierdzeniu P24 lub rozliczeniu całości punktami. Utrwalenie płatności, księgowania i aktywacja są atomowe. Zamówienie oczekujące może przejść do EXPIRED lub CANCELLED. ACTIVE kończy się jako COMPLETED, gdy wszystkie dni są zakończone lub anulowane, albo CANCELLED, gdy anulowano każdy dzień. |
| Dostawa | W bazie SCHEDULED → CANCELLED albo COMPLETED. API pokazuje LOCKED dla zaplanowanej dostawy, jeżeli data jest wcześniejsza niż dziś + 4 dni w Warszawie. Zmiana nie dotyczy dostawy anulowanej, zakończonej, zablokowanej lub objętej oczekującą dopłatą. Przy zmianie daty sprawdzane są oba terminy. |
| Modyfikacja | QUOTED → APPLIED dla operacji bez dopłaty lub po rozliczeniu całej dopłaty punktami. QUOTED → PENDING_PAYMENT → APPLIED przy płatności zewnętrznej. Wygaśnięcie, niepowodzenie albo rezygnacja przed zastosowaniem kończą proces jako EXPIRED, FAILED albo CANCELLED. Wcześniejsza dieta obowiązuje do zatwierdzenia. |
| Płatność | PENDING → VERIFIED dopiero po sprawdzeniu podpisu, identyfikatorów, kwoty i waluty oraz potwierdzeniu u operatora. Alternatywne zakończenia to FAILED, CANCELLED i EXPIRED. Potwierdzenie po wygaśnięciu, po zmianie terminu lub po skutecznym rozliczeniu innej próby trafia do REVIEW. Rozliczenie ręczne jest audytowane; ponowna aktywacja wykorzystanych terminów jest zabroniona. |
| Rezerwacja | HELD → CONSUMED, RELEASED albo EXPIRED. Wygasła partia nie zwiększa dostępnego salda po zwolnieniu rezerwacji. |

## Wymagania dla migracji i transakcji

- **Unikalność warunkowa.** Migracje dodają indeksy UNIQUE dla `lower(email)` żywych kont, jednego domyślnego aktywnego adresu na właściciela oraz jednej skutecznej płatności dla zamówienia albo modyfikacji. Równoczesne aktywne próby dla tego samego celu ogranicza się do jednej. Aktywny token promocji może być zarezerwowany dla jednego zamówienia. Zakresy dat opublikowanych cykli nie mogą się nakładać.
- **Właściciel i spójność.** Wycena, adres, promocja, zamówienie oraz portfel należą do tego samego użytkownika. Dzień w URL musi należeć do zamówienia. Każda porcja wskazana w zmianie należy do tego dnia. Partie muszą należeć do portfela rezerwacji. Powiązania wymusza się złożonymi kluczami obcymi albo odroczonymi wyzwalaczami dla zależności przechodnich. Dla zapisów finansowych obowiązuje RESTRICT; wycofanie oferty katalogowej jest logiczne.
- **Potwierdzenie.** Pod jedną transakcją sprawdzić czas wyceny, wersje dni, saldo, ważność promocji, aktualność zweryfikowanego adresu i menu. Powiązać ofertę z konkretnym użytkownikiem i poleceniem. Przy konflikcie zwrócić 409 i umożliwić nową wycenę. Grupa anulowanych dostaw jest zatwierdzana w całości. Kolejność blokad dla wszystkich ścieżek: portfel, zamówienia po UUID, dni po UUID, partie FEFO, rezerwacje i próby płatności. Otwartą dopłatę sprawdzać po zablokowaniu dnia.
- **Niezmienniki finansowe.** Suma wartości pierwotnych dni = wartość zakupu netto. Suma bieżących wartości włączonych posiłków = bieżąca wartość dnia; po anulowaniu dostępna wartość do zwrotu to zero. Suma niewróconych źródeł pokrywa bieżące rozliczenie. Suma wydanych i zarezerwowanych środków nie przekracza ważnego salda partii. Transakcje, finansowanie i audyt zapisywać atomowo. Indeks unikatowy klucza zdarzenia obejmuje typ operacji, źródło i partię. Ponowienie HTTP odtwarza odpowiedź tylko przy identycznym użytkowniku, operacji, kluczu i treści.
- **Usługi zewnętrzne.** Połączenia z P24 i SMTP odbywają się poza długotrwałymi blokadami. Przed rejestracją płatności zapisuje się lokalną próbę i numer sesji; timeout wymaga uzgodnienia tej próby przed kolejną rejestracją. Po weryfikacji callbacku krótka transakcja zapisuje wynik, księguje środki i tworzy wpis outbox. Dostarczenie wiadomości może być ponowione niezależnie. Podpis P24 jest oddzielny od sesji użytkownika. [Dokumentacja P24](https://developers.przelewy24.pl/)
- **Raporty i zadania.** Płatności raportuje się po zweryfikowanych próbach. Powracający klient ma przynajmniej dwa opłacone zamówienia w historii. Dla zakresu raportu kolejnym zakupem jest zamówienie opłacone w zakresie, które ma wcześniejszy opłacony zakup. Worker raz na okres wykonuje wygaszanie i przypomnienia, z dzierżawą i wznowieniem po awarii. Oferta przedłużenia wychodzi 3 dni przed ostatnią aktywną dostawą; token obowiązuje domyślnie 7 dni, przypomnienia o punktach przypadają 30 i 7 dni przed wygaśnięciem.

## Przykład rozliczenia

Za 31 dostaw Leśnej Uczty po 85 zł kwota bazowa wynosi 263 500 gr. Po rabacie 15% klient płaci 223 975 gr, czyli 7 225 gr za dzień. Zmiana jednej dostawy na Dziką Klasykę obniża wartość dnia do 5 525 gr i tworzy partię 1 700 jednostek. Przy kolejnym zakupie za 6 500 gr klient wykorzystuje 1 700 jednostek i płaci 4 800 gr przez P24. Późniejsze anulowanie **pierwszej, zmienionej** dostawy tworzy nową partię 5 525 jednostek. Saldo wynosi 5 525, zaś łącznie za pierwotną dostawę przyznano 7 225 jednostek. Anulowanie **drugiej** dostawy musi przywrócić 1 700 jednostek do ich pierwotnej partii i utworzyć nową partię wyłącznie dla 4 800 jednostek.

Przy projektowaniu przyjęto grosz jako wspólną jednostkę rozliczeń i proporcjonalny podział finansowania. W odbiorze należy odtworzyć ten przykład w PostgreSQL, także przy równoległym potwierdzeniu i wielokrotnym callbacku.
