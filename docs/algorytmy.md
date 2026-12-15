# Algorytmy i przykłady obliczeń

Przykłady stosują [początkową politykę cen](../backend/migrations/versions/0002_wallet.sql). Jedna jednostka rozliczenia to grosz lub 0,01 pkt. Przykłady pokazują oczekiwane wyniki. Nazwy funkcji testowych i numery P odsyłają do [inwentarza testów i planu uzupełnień](testy.md). Częściowe pokrycie nie potwierdza pełnego przebiegu.

## 1. Cena wariantu

Wyznaczyć kwotę dnia z ceny bazowej w groszach, kcal i obowiązującej polityki. Sprawdź aktywność diety i wybór jednego z siedmiu wariantów. Dolicz pełne kroki od 1000 kcal. Pomnóż wynik przez liczbę dni przed naliczeniem rabatu.

```text
kroki = (kcal − 1000) div 250
dzień = baza + kroki × 400
zwróć dzień, dzień × liczba_dni
```

Leśna Uczta 2000 kcal kosztuje 6900 + 4 × 400 = 8500 gr. Nie interpoluj ceny dla wariantu spoza katalogu.

[api_common.py](../backend/api_common.py) — variant_price. [Testy](testy.md) — test_estimate_and_session.

## 2. Rabat ilościowy

Obliczyć rabat i netto z ceny dnia, liczby dostaw i progów reguły. Wybierz ostatni osiągnięty próg. Porównaj z ofertą przedłużenia według punktu 13. Zaokrąglij rabat raz na poziomie zakupu do pełnego grosza.

```text
progi = {1→0, 11→5, 21→10, 31→15}
p = maksimum(rabat_z_progu, przedłużenie)
rabat = (brutto × p + 50) div 100
zwróć rabat, brutto − rabat
```

31 × 85 zł daje 2635 zł. Rabat 395,25 zł obniża kwotę do 2239,75 zł. Dla 30 dni próg wynosi jeszcze 10%.

[api_common.py](../backend/api_common.py) — estimate. [Testy](testy.md) — test_promotion_read_only_and_pricing_from_database, discountThresholds (demo).

## 3. Generowanie jadłospisu

Dla diety, daty i wersji cyklu odtworzyć pięć receptur dnia. Importer losuje deterministyczne permutacje receptur dla każdej kategorii. Jeśli pierwsza pozycja powtarza ostatnią z poprzedniego bloku, zamienia dwie pierwsze. API wybiera wersję obowiązującą w dacie dostawy.

```text
dla każdej kategorii dopełnij serię do 28 dni
numer = 1 + poprawne_modulo(data − data_odniesienia, 28)
zwróć menu[wersja, dieta, numer]
```

5 stycznia 2026 i 2 lutego 2026 to dzień 1 pierwszego cyklu. Brak wersji lub niepełny skład uniemożliwia przygotowanie menu.

[catalog.py](../backend/catalog.py) — seed oraz [menu.py](../backend/menu.py) menus_for_dates. [Testy](testy.md) — test_all_variants_and_menu_cycle, test_cycle_overlap.

## 4. Skalowanie porcji

Z receptury, ograniczeń gramatury i energii docelowej wyznaczyć masy oraz makroskładniki. Wyznacz cel według udziałów 25/10/35/10/20%. Bez ograniczeń użyj proporcji. Dla ograniczeń pozostaw stałe składniki, ogranicz pozostałe do ich przedziałów i przez 48 kroków bisekcji szukaj mnożnika. Przelicz wartości na 100 g.

```text
energia = suma(gramy × kcal_na_100_g / 100)
mnożnik = proporcja albo bisekcja
gramy = zaokrąglij(ogranicz(masa × mnożnik), 0.01)
odrzuć odchylenie energii powyżej 2%
```

Dla 2000 kcal pierwsza porcja ma cel 500 kcal. Receptura 400 kcal bez ograniczeń wymaga mnożnika 1,25. Zerowa energia lub nieosiągalny cel powodują błąd menu.

[menu.py](../backend/menu.py) — portion_weights, portioned_menu. [Testy](testy.md) — test_fixed_and_bounded_portions.

## 5. Walidacja terminów

Ocenić listę dat względem dnia w Warszawie, liczby dostaw, limitu i wyboru weekendów. Zweryfikuj format, unikalność i liczbę dat. Dla każdej sprawdź oba końce okna i weekendy. Wskaż naruszenie zamiast przesuwać ręcznie wybrane dni.

```text
od = dziś + 4 dni
do = dziś + horyzont
zaakceptuj gdy każda data mieści się w oknie i spełnia filtr
```

We wtorek najwcześniejsza jest sobota. Przy pomijaniu weekendów odpada również niedziela. Duplikat daty nie tworzy drugiej porcji w tym samym zamówieniu.

[delivery_dates.py](../backend/delivery_dates.py) — DateSelection, DeliveryWindow.blocked_reason. [Testy](testy.md) — test_manual_selection, test_warsaw_midnight_and_leap_day.

## 6. Automatyczny wybór dni

Z początku, opcjonalnego końca i liczby N zwrócić dokładnie N dostępnych terminów. Przetnij zakres z oknem dostaw. Idź rosnąco po datach, pomijając zablokowane. W przedziale domkniętym pobierz do N+1 terminów, żeby wykryć nadmiar.

```text
limit = N + (1 jeżeli podano koniec, inaczej 0)
daty = pierwsze(limit, dostępne_w_zakresie)
jeżeli liczba(daty) ≠ N, zgłoś błąd
zwróć daty
```

Od dostępnego piątku trzy dni robocze to piątek, poniedziałek i wtorek. Domknięcie przedziału w środę da cztery daty i błąd. Filtr weekendów nie wyklucza świąt w tygodniu.

[delivery_dates.py](../backend/delivery_dates.py) — DeliveryWindow.generate. [Testy](testy.md) — test_lead_time_and_weekends, test_closed_range_and_holiday.

## 7. Odległość Haversine’a

Z punktu adresu oraz współrzędnych regionów obliczyć najbliższe miasto, dystans w km i decyzję o zasięgu. Zamień współrzędne na radiany. Oblicz odległość po powierzchni kuli do każdego centrum. Porównaj niezaokrąglony wynik z promieniem najbliższego centrum.

```text
a = sin²(Δφ/2) + cos(φ1) × cos(φ2) × sin²(Δλ/2)
d = 2 × 6371.0088 × asin(√ogranicz(a, 0, 1))
zwróć minimum(d), minimum(d) ≤ promień
```

Identyczne punkty dają 0 km. Dokładnie 50 km mieści się w obecnym promieniu. Brak jednoznacznego geokodowania nie daje zgody na dostawę.

[geocoding.py](../backend/geocoding.py) — distance_km i [addresses.py](../backend/addresses.py). [Testy](testy.md) — P1.

## 8. Anulowanie dostawy

Z identyfikatora, wersji i finansowania ustalić zwrot i oznaczyć dzień jako anulowany. Sprawdź właściciela, termin i otwarte zmiany. Wyłącz porcje i wyceń dzień na zero. Pod blokadą ponów kontrolę, rozlicz niewrócone źródła i zapisz wersję oraz historię.

```text
sprawdź(dzień, wersja)
zwrot = suma(wartości włączonych porcji)
rozlicz(zwrot) i zapisz CANCELLED w jednej transakcji
```

Po obniżce z 72,25 do 55,25 zł do zwrotu pozostaje 55,25 pkt. Powtórzenie nie może dodać drugiego zwrotu. Konflikt w grupie blokuje całą grupę.

[change_settlement.py](../backend/change_settlement.py) — confirm_change, settle_batch. [Testy](testy.md) — test_refund_and_duplicate_confirmations (rozliczenie), P2.

## 9. Modyfikacja zamówienia

Z aktualnego dnia i proponowanej zmiany wyznaczyć nową wartość, zwrot oraz dopłatę. Odtwórz stan, sprawdź wersję i przygotuj nowe porcje, datę lub adres. Zachowaj rabat zakupu. Potwierdź wycenę po ponownej kontroli. Przy dopłacie pieniężnej zachowaj poprzedni dzień do weryfikacji.

```text
różnica = suma(nowe włączone porcje) − stara_wartość
zwrot = max(0, −różnica)
dopłata = max(0, różnica) − zaakceptowane_punkty
zastosuj po rozliczeniu
```

72,25 → 55,25 zł daje 17 pkt. Powrót do 72,25 zł z wykorzystaniem 5 pkt wymaga 12 zł dopłaty. Przy zmianie daty sprawdź zajętość nowego terminu.

[change_quotes.py](../backend/change_quotes.py) — prepare_change i [change_settlement.py](../backend/change_settlement.py). [Testy](testy.md) — test_pending_change_and_cutoff, P2.

## 10. Przyznawanie i przywracanie punktów

Z kwoty obniżki i źródeł finansowania porcji wyliczyć wpisy księgi. Podziel zwrot proporcjonalnie według pozostałych wkładów. Rozdziel reszty w pełnych jednostkach. Zwiększ zwróconą część finansowania i zgrupuj wynik po partiach.

```text
dla źródła pieniężnego utwórz partię i GRANT
w przeciwnym razie RESTORE w dawnej partii
jeśli już wygasła, dopisz EXPIRE
```

65 zł pokryte 17 pkt i 48 zł daje przy pełnym zwrocie 17 pkt z dawnym terminem i 48 pkt z nowym. Brak pokrycia przerywa operację.

[change_settlement.py](../backend/change_settlement.py) — refund_portions. [Testy](testy.md) — test_restore_of_expired_points, test_refund_and_duplicate_confirmations.

## 11. FEFO

Dobrać partie do żądanej liczby jednostek tak, aby w pierwszej kolejności użyć najwcześniej wygasających. Zablokuj portfel. Odejmij ważne blokady od salda aktywnych partii. Uporządkuj według ważności, czasu przyznania i UUID. Rezerwację powiąż z przydziałami.

```text
dla partii w kolejności FEFO pobierz min(wolne, brakuje)
zmniejsz brakuje i zakończ przy zerze
jeżeli brakuje > 0, odrzuć operację
```

Przy partiach 12 i 23 pkt oraz żądaniu 20 pkt zużyj 12 i 8 pkt. Przy równoczesnych zakupach drugi nie może wykorzystać zablokowanych środków.

[orders.py](../backend/orders.py) — select_lots, book_points. [Testy](testy.md) — test_full_points_funding_and_promotion, test_competing_orders_reserve_only_once, P3.

## 12. Wygasanie punktów

Z terminu partii i księgi obliczyć dostępne środki oraz wpis wygaśnięcia. Koniec ważności następuje z początkiem daty w Warszawie. Odczyt salda pomija wygasłe partie nawet przed przebiegiem workera. Worker zwalnia przeterminowane blokady i zamyka dodatnie salda.

```text
zwolnij_wygasłe_rezerwacje()
dla partii z terminem ≤ dziś i saldem > 0 dodaj EXPIRE(−saldo)
```

Partia z 29 lutego 2024 wygasa 28 lutego 2025. Przy saldzie 5 pkt wpis wynosi −500 jednostek. Kolejny przebieg zastaje zero.

[point_jobs.py](../backend/point_jobs.py) — process_wallet i [loyalty.py](../backend/loyalty.py). [Testy](testy.md) — test_available_points_and_no_reservations, P3.

## 13. Rabat za przedłużenie

Z dostępnej oferty właściciela i rabatu ilościowego wybrać jedną korzyść. Trzy dni przed ostatnią zaplanowaną dostawą worker kwalifikuje zamówienie do wysyłki. Oferta 10% jest ważna 168 godzin. Sprawdź właściciela, termin i stan wykorzystania. Rezerwuj tylko zwycięską promocję przy zakupie.

```text
jeśli oferta > próg, wybierz przedłużenie
w przeciwnym razie wybierz próg lub brak rabatu
```

Przy 11 dniach wygrywa 10% zamiast 5%. Przy 21 dniach remis zachowuje kod, przy 31 dniach obowiązuje 15%. Sama wycena nie zużywa oferty.

[renewals.py](../backend/renewals.py) — enqueue_due, publish_sent i [order_quotes.py](../backend/order_quotes.py). [Testy](testy.md) — test_applied_promotion_only, P4.

## 14. Zapotrzebowanie na składniki

Dla zakresu dat i filtrów obliczyć ilości zakupowe z faktycznych porcji. Wybierz opłacone dni zaplanowane lub zakończone. Policz porcje przed rozwinięciem JSONB. Zsumuj gramatury po identyfikatorze produktu. Dopiero wtedy przelicz jednostki.

```text
gramy = suma(masy składnika we włączonych porcjach)
jeżeli jest przelicznik, sztuki = sufit(gramy / masa_sztuki)
inaczej od 1000 g pokaż kilogramy
```

Dwie porcje po 55 g jaja dają 110 g, czyli 3 sztuki po 50 g. Pominięta porcja i anulowany dzień nie wchodzą do sumy.

[kitchen.py](../backend/kitchen.py) — REPORT, report, export_csv. [Testy](testy.md) — P5.

## 15. Statystyki i ponawianie zakupów

Dla klienta lub okresu ustalić liczbę zakupów, powroty i popularność diet. Ponumeruj opłacone zamówienia osobno dla klienta według czasu płatności i UUID. Potem ogranicz okres. Ranking grupuj według pierwotnej diety. Ponowienie w historii prowadzi do nowej konfiguracji i aktualnej wyceny.

```text
nr = row_number(klient, paid_at, id)
powtórne = licz(nr > 1 w okresie)
ranking = grupuj_zakupy(wariant_początkowy)
```

Klient kupił raz w listopadzie i dwukrotnie w grudniu. Grudzień zawiera dwa kolejne zakupy jednego klienta. Nieopłacona próba nie zwiększa wyniku.

[dashboards.py](../backend/dashboards.py) — admin_statistics, [customer_statistics.py](../backend/customer_statistics.py) i [OrderHistory.kt](../mobile/app/src/main/java/pl/dietaudzika/app/presentation/OrderHistory.kt). [Testy](testy.md) — test_history_and_active_pages (odczyt), P6.
