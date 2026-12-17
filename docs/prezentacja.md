# Pokaz projektu przed prowadzącym

Proponowany czas to 15–20 minut po przygotowaniu środowiska. Główne pytanie pokazu brzmi „Jak zmiana jednego opłaconego dnia wpływa na portfel klienta i pracę kuchni?”. Zachowaj numer zamówienia i wybraną datę przez cały pokaz. Poniższe wartości są oczekiwaniami do sprawdzenia.

## Przygotowanie przed zajęciami

1. Skorzystaj z [instrukcji głównej](../README.md). Otwórz Android Studio z folderem `mobile`, [Mailpit](http://127.0.0.1:8025), [Swagger UI](http://127.0.0.1:8000/docs) i DBeaver z [zapytaniami](database/raporty.sql). Używaj fikcyjnych danych. Nie pokazuj tokenów, haseł ani pliku środowiska.
2. Przygotuj zweryfikowany przez własny geokoder adres w mieście referencyjnym oraz drugi, oddalony od wszystkich centrów o ponad 20 km. Pełny zakup wymaga publicznego HTTPS kierującego powiadomienia do tego samego API, konta P24 Sandbox i skonfigurowanego geokodera. Przy zdalnej bazie korzystaj z jej własnej skrzynki i kont. Lokalny Mailpit nie odbierze automatycznie poczty z Render.
3. Na lokalnej bazie pokazowej wykonaj import w dniu pokazu. Powtórzenie nie przesuwa dat. Ustaw hasło [konta pokazowego](database/uruchomienie.md#konto-pokazowe-w-androidzie) i oddzielnie przygotuj administratora. Zachowaj wiadomość o przedłużeniu.

```powershell
docker compose exec api python demo.py --presentation
docker compose exec api python bootstrap_admin.py
docker compose exec worker python worker.py --once
```

Ostatnie polecenie obsługuje bieżący okres i pocztę. Nie przesuwa zegara ani nie wymusza powtórki zakończonych zadań. Konto z importu służy do pokazania historii i zdarzeń zależnych od czasu. Płatności oznaczone DEMO nie potwierdzają integracji z operatorem.

## Wariant z ręcznym uruchamianiem zadań

Wybierz ten wariant **zamiast zwykłego importu** na osobnej, nowej lokalnej bazie, gdy chcesz pokazać zmianę stanu na żywo. Najpierw uruchom Compose i poczekaj na gotowość API. Na czas pokazu wstrzymaj lokalny worker, aby nie rozliczył zdarzeń wcześniej. Po zakończeniu wznowi obsługę kolejki.

```powershell
docker compose stop worker
try {
    docker compose exec api python demo.py --prepare-presentation
    if ($LASTEXITCODE -ne 0) { throw "Nie udało się przygotować importu." }
    foreach ($job in 'deliveries', 'points', 'renewals') {
        Read-Host "Sprawdź dane w DBeaver i naciśnij Enter przed zadaniem $job"
        docker compose exec api python demo.py --presentation-job $job
        if ($LASTEXITCODE -ne 0) { throw "Błąd zadania $job" }
    }
} finally {
    docker compose start worker
}
```

| Zadanie | Oczekiwany efekt przy pierwszym wykonaniu na świeżym zestawie |
|---|---|
| `deliveries` | Zapytanie 5 pokazuje trzy zakończone dni POKAZ-HIST i zamknięcie zamówienia. |
| `points` | W zapytaniu 9 saldo księgowe przeterminowanej partii spada z 5 pkt do zera. Zapytanie 8 już wcześniej wykluczało ją z dostępnego salda. Powstają przypomnienia dla dwóch ważnych partii. |
| `renewals` | Oferta POKAZ-DZIS trafia do kolejki. Po wznowieniu workera wiadomość powinna pojawić się w Mailpit. |

Każde polecenie działa tylko na koncie pokazowym i korzysta z czasu bazy. Nie wpisuje fikcyjnych dat do harmonogramu workera. Ponowny import nie cofa zakończonych zdarzeń. Wynik zero może oznaczać wcześniejsze rozliczenie. Po przerwaniu sesji sprawdź stan workera poleceniem `docker compose ps worker`. Pierwszy reset hasła wykonaj po wznowieniu poczty.

## Przebieg

| Czas | Co zrobić | Co pokazać prowadzącemu |
|---|---|---|
| 0–2 min | Uruchom aplikację od zamkniętego procesu. Pokaż logo systemowego ekranu startowego i osobne wejście do demo. Wybierz **Załóż konto**, zarejestruj nową osobę, otwórz link z poczty, zweryfikuj konto i zaloguj się. | Konto ma własną sesję. Pokaż stan weryfikacji w zapytaniu 1. |
| 2–5 min | W katalogu ośmiu diet wybierz Leśną Ucztę. Zmień 1750 na 2000 kcal, następnie 30 na 31 dni. | Cena dzienna rośnie z 81 do 85 zł. Rabat rośnie z 10 do 15%. Dla 31 dni wycena wynosi 2635 − 395,25 = 2239,75 zł przed punktami. |
| 5–7 min | Spróbuj wybrać dziś + 3 dni. Włącz pomijanie weekendów i wygeneruj 31 dat. Wprowadź adres poza zasięgiem, następnie dostępny. | Trzy pełne dni wyprzedzenia oznaczają najwcześniej dziś + 4. Pokaż decyzję API i podsumowanie z adresem. |
| 7–9 min | Potwierdź zakup i opłać go wyłącznie w sandboxie. Po powrocie odczytaj status. Otwórz kalendarz aktywnej diety i rozwiń posiłek. | Porównaj stan próby z zapytaniem 7. Pokaż aktywację po weryfikacji, masę, alergeny i makroskładniki. |
| 9–12 min | Wybierz przyszły edytowalny dzień i anuluj go. Otwórz skarbonkę. Drugi dzień zmień na Dziką Klasykę 2000 kcal. Na innej dacie usuń posiłek, a dla tańszego dnia pokaż powrót do droższej diety i dopłatę. | Przy pierwotnej płatności bez punktów anulowanie daje 72,25 pkt, a obniżka 17 pkt. Pokaż daty ważności, historię i wartości przed zmianą oraz po niej. Dopłatę potwierdź w sandboxie. |
| 12–14 min | Rozpocznij kolejny zakup z historii i wykorzystaj punkty. Na koncie pokazowym otwórz wiadomość dotyczącą POKAZ-DZIS. Porównaj ofertę 10% przy 11 i 31 dniach. Przełącz motyw dzienny i nocny. | Pokaż rezerwację lub wydanie w zapytaniach 8–9. Dla 31 dni pozostaje korzystniejszy próg 15%. Nie sumuj rabatów. |
| 14–17 min | Zaloguj się jako administrator. Znajdź klienta, jego zamówienia, historię i statystyki powrotów. Wybierz zakres zmienionej dostawy, otwórz raport kuchni i zapisz CSV. | Zapytania 2–6 i 10 pokazują zakupy i dostawy. W zapytaniu 11 ustaw ten sam zakres co w panelu. Porównaj jeden produkt w gramach oraz brak anulowanej dostawy. |
| 17–20 min | Otwórz PostgreSQL i Swagger UI. Pokaż wycenę i jej model odpowiedzi. W fazie odbioru uruchom [testy backendu](testy.md), pokaż raporty Androida, przebieg GitHub Actions i konfigurację Render lub gotowość zdalnego API. | Wskaż konkretną wersję i rzeczywisty wynik. Gdy nie ma wykonanego wdrożenia, pokaż konfigurację i wyraźnie zaznacz brak potwierdzenia działania. |

## Gdy integracja jest niedostępna

### Lokalna symulacja płatności

Na emulatorze można pokazać zakup i dopłatę na lokalnej stronie płatności bez konta operatora. Dopisz `LOCAL_DEMO_PAYMENTS=1` do lokalnego `.env` i wykonaj `docker compose up -d --build --wait`. Symulator działa przy lokalnym `PUBLIC_BASE_URL=http://127.0.0.1:8000` i poczcie kierowanej do Mailpit. Użyj APK debug z lokalnym adresem API.

Użyj fikcyjnego konta i zapisanego adresu pokazowego. W zamówieniu zostaw część kwoty do opłacenia, a w potwierdzeniu wybierz **Przejdź do płatności**. W osobnym oknie wybierz **Kartę** albo **BLIK**, podaj fikcyjne dane i kliknij **Zatwierdź płatność**. Możesz również wybrać **Anuluj próbę**. Po kliknięciu **Wróć do aplikacji** aplikacja odczyta wynik z lokalnego API. Rozliczenie zapisuje próbę w PostgreSQL jako `DEMO`. Dane z pól formularza nie są przesyłane, a środki nie są pobierane.

### Pozostałe integracje

Bez geokodera skorzystaj z zapisanego adresu pokazowego. Bez konta Przelewy24 pokaż lokalną płatność testową. Zamówienie POKAZ-PLAN pozwala pokazać opłacone porcje, zwrot i raport kuchni na wczytanych danych. Jeśli zdalny backend nie działa, pokaż [konfigurację wdrożenia](deployment/render.md) i lokalne API. Przy braku wiadomości sprawdź stan workera, datę ostatniej zaplanowanej dostawy i poprzednie wysyłki.
