# Kontrakt między aplikacją Android i FastAPI

Specyfikacja OpenAPI 3.1 opisuje modele JSON, uwierzytelnienie, parametry, błędy i odpowiedzi dla klienta, administratora oraz integracji płatniczej. Można ją otworzyć lokalnie w edytorze OpenAPI. Ścieżki biznesowe mają prefiks `/api/v1`; stan procesu i jego gotowość są pod `/health/live` i `/health/ready`. Implementację tras zawiera [router FastAPI](../../backend/api.py). Po zalogowaniu klient korzysta z danych serwera. Przed zalogowaniem udostępnia lokalną symulację. [OpenAPI](openapi.json) · [Przykładowa wymiana danych](examples/zakup-i-punkty.json) · [Specyfikacja formatu](https://spec.openapis.org/oas/v3.1.0.html)

## Przepływy widoczne w Androidzie

| Ekran | Odczyt lub polecenie | Zachowanie klienta |
|---|---|---|
| Start i katalog | `GET /diets`, `GET /diets/{diet_id}`, warianty i menu | Lokalny slug z DemoCatalog może służyć do wyszukania diety. Identyfikatory do dalszych żądań pochodzą z odpowiedzi serwera. |
| Konfigurator | `POST /orders/estimate` | Wysyła wariant i liczbę dni. Pokazuje cenę dzienną, rabat i następny próg jeszcze przed podaniem adresu. |
| Kalendarz wyboru | `GET /calendar/availability`, `POST /calendar/generate-dates` i `validate-dates` | Serwer sprawdza trzy pełne dni wyprzedzenia. Przy przedziale wymagane są dokładnie zamówione dni. Niedostępność informuje o przyczynie. |
| Adres | `POST /addresses/validate`, `POST /addresses` | Geokodowanie zwraca najbliższe miasto i dystans. Przerwa w dostępie do usługi daje 503. Poprawnie rozpoznany adres poza promieniem daje `deliverable=false`. |
| Podsumowanie | `POST /orders/quote` | Klient wysyła wybrane daty, adres i liczbę jednostek punktowych. Pokazuje wynik i termin ważności. Zmiana wyboru wymaga nowej wyceny. |
| Zakup i płatność | `POST /orders`, `POST /payments/create`, `GET /payments/{payment_id}/status` | Po opuszczeniu przeglądarki klient wznawia odczyt stanu pod zapisanym identyfikatorem. Przy zerowej należności serwer rozlicza punkty od razu i zwraca ACTIVE. |
| Moje dostawy | `GET /orders/active`, `GET /orders/{order_id}/days`, szczegóły wybranego dnia | Kalendarz łączy wyniki wszystkich zamówień po dacie i zachowuje każdy day_id. Identyfikator dnia, wersja, cena i menu pochodzą z tego samego odczytu. |
| Zmiana, anulowanie, dopłata | `POST .../modification-quote`, następnie `.../modify` lub `.../cancel` | W podglądzie klient widzi stan po zmianie, zwrot i dopłatę. Potwierdza identyfikator wyceny. PENDING_PAYMENT wymaga rozliczenia zmiany; dotychczasowy jadłospis obowiązuje do APPLIED. |
| Leśna skarbonka | `GET /loyalty/wallet`, `/transactions`, `/lots`, `/expiring` | Klient formatuje saldo i historię. Po zapisie odświeża dzień oraz portfel; w nowym zakupie ponownie pyta o wycenę z punktami. |
| Konto, promocje i panel administratora | Grupy Sesja, Profil, Promocje i Administracja w specyfikacji | Dostęp administracyjny wymaga roli ADMIN sprawdzanej przez serwer. Listy dostaw na dany dzień i raporty kuchenne korzystają z tego samego stanu opłaconych zamówień. |

## Zatwierdzenie i ponawianie

Wycena jest związana z zalogowanym klientem i konkretną operacją. Ważność wyceny podaje API. Rezerwacja punktów trwa najwyżej do wygaśnięcia płatności lub najwcześniejszej zajętej partii. Punkty i promocje rezerwuje się przy potwierdzeniu zakupu lub dopłaty. Odczyt wyceny nie zmienia salda. Wyliczenia porcji, wartości i punktów należą do serwera.

Każde potwierdzenie zmieniające stan finansowy i utworzenie próby płatności wymagają nagłówka `Idempotency-Key` z UUID. Android zachowuje klucz przy ponowieniu tej samej operacji po utracie połączenia. Zmieniona treść lub nowa decyzja klienta dostaje nowy klucz. Sprawdzenie wcześniej zapisanego wyniku poprzedza sprawdzenie wygaśnięcia wyceny. Podczas rejestracji płatności ponowienie wznawia tę samą próbę. Kwoty i daty widoczne w zwróconej wycenie nie są parametrami potwierdzenia.

Serwer zwraca błąd jako `{code, message, request_id, details}`. Wartość `code` służy klientowi do wyboru zachowania, a polskie `message` można wyświetlić użytkownikowi.

| HTTP | Przykładowy kod | Reakcja |
|---|---|---|
| 401 | SESSION_EXPIRED | Raz odświeżyć sesję; po niepowodzeniu przejść do logowania. |
| 403 / 404 | VERIFICATION_REQUIRED / NOT_FOUND | Pokazać weryfikację konta albo wrócić do listy. Odczyt cudzego zasobu zwraca taki sam 404 jak brak zasobu. |
| 409 | QUOTE_EXPIRED, DAY_VERSION_CONFLICT, POINTS_UNAVAILABLE, IDEMPOTENCY_KEY_REUSED | Pobrać aktualny stan i nową wycenę, pokazać ją przed kolejnym potwierdzeniem. |
| 422 | INVALID_DATES, OUTSIDE_REGION | Poprawić wskazane pole lub wybór. |
| 429 / 503 | RATE_LIMITED / PROVIDER_UNAVAILABLE | Umożliwić ponowienie. Przy niepewnym wyniku płatności najpierw sprawdzić stan istniejącej próby. |

Lista z paginacją zwraca `items` i `next_cursor` (null na końcu). Serwer porządkuje po kluczu biznesowym, a przy remisie po UUID. Kursor jest nieprzezroczysty, związany z filtrem i właścicielem. Daty dostaw mają postać RRRR-MM-DD, znaczniki czasu zapisuje się w UTC. Pola `*_grosz` i `*_units` są całkowite. Wpisy księgi mają znak. Brak pola opcjonalnego oznacza, że wartość nie dotyczy danego stanu, np. redirect_url po rozliczeniu.

## Sprawdzenie kontraktu

Z katalogu projektu polecenie `python docs/api/verify_contract.py` sprawdza OpenAPI, strukturę żądań i odpowiedzi przykładu, uprawnienia tras administracyjnych, powiązania identyfikatorów oraz bilans zakupu i zwrotów. Skrypt korzysta z pakietów `openapi-spec-validator` oraz `jsonschema` w środowisku walidacyjnym.

Aby porównać wykonywane przez Pytest odpowiedzi JSON z kontraktem, uruchom audyt na jednorazowym PostgreSQL. Zakres podany w wyniku to liczba zaobserwowanych par operacja i status HTTP. Pobranie Swagger UI wyświetla ten sam plik kontraktu, z którego korzysta audyt.

```powershell
$env:PYTHONPATH = (Resolve-Path docs/api).Path
.\.venv\Scripts\python.exe -m pytest -q -p audit_responses backend/tests --postgres-container
```

## Rabaty i wartość punktów w kreatorze

Panel klienta odczytuje `quantity_discount_tiers` z `GET /users/me/dashboard`. Wstępna wycena może zwrócić `next_better_discount` z liczbą dodatkowych dni oraz procentem wyższym od rabatu już zastosowanego. Jeżeli w limicie zamówienia nie ma korzystniejszego progu, serwer pomija to pole.

Po wybraniu terminów i adresu `POST /orders/quote` zwraca `total_savings_grosz`, czyli różnicę między ceną bazową i pozostałą należnością po rabacie i punktach. `GET /loyalty/wallet` podaje `available_value_grosz` po odjęciu rezerwacji i przeliczeniu dostępnych jednostek zgodnie z polityką cenową. Aplikacja wyświetla te kwoty w złotych.

## Ponowienie płatności z punktami

Anulowanie oczekującej próby i odrzucenie rejestracji przez P24 Sandbox zwalniają punkty użyte w zakupie lub dopłacie. Zapisane partie zachowują daty ważności. Po utracie odpowiedzi klient ponawia żądanie z tym samym kluczem, aby odczytać wynik tej próby. Nowa próba po anulowaniu lub odrzuceniu używa kolejnego klucza. Backend sprawdza saldo, rezerwuje punkty według FEFO i ogranicza termin płatności do ważności najwcześniejszej użytej partii. Brak środków na ponowną rezerwację powoduje odpowiedź HTTP 409 z kodem `POINTS_UNAVAILABLE`.

## Przedłużenie z linku

Po sprawdzeniu kodu właściciela `POST /promotions/validate` podaje najwcześniejszą datę dostawy według kalendarza zakupu w Warszawie (`earliest_delivery_date`). Dla zamówienia z co najmniej jedną zaplanowaną lub zrealizowaną dostawą zwraca też ostatnią datę (`source_last_delivery`) i informację o przerwie (`delivery_gap`). Przerwa oznacza co najmniej jeden pełny dzień kalendarzowy pomiędzy ostatnią dostawą a najwcześniejszą nową dostawą. Daty uwzględniają anulowania i przeniesienia zapisane przed otwarciem oferty. Ostateczne terminy klient wybiera w kreatorze.

Raport sprzedaży i panel administratora podają liczbę opłaconych zamówień ze zweryfikowanego linku (`link_renewals`) oraz liczbę opłaconych zamówień z faktycznie zastosowaną promocją (`discounted_renewals`). Zakup może należeć do obu grup. Raport okresowy przypisuje zakup do daty opłacenia. Dla starszych zamówień pochodzenie z linku wymaga zapisanego potwierdzenia źródła.
