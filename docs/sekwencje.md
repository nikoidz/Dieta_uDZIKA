# Sekwencje operacji

Ścieżki są skrócone względem prefiksu `/api/v1/`. Diagramy przedstawiają zależności między uczestnikami. Pełne pola żądań i odpowiedzi zawiera [kontrakt HTTP](api/openapi.json). Powrót z przeglądarki i callback mogą nadejść w dowolnej kolejności.

## 1. Rejestracja i weryfikacja

```mermaid
sequenceDiagram
    participant K as Użytkownik
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    participant W as Worker
    participant E as Poczta
    A->>B: POST auth/register z akceptacją zasad
    B->>D: Konto UNVERIFIED, skrót tokenu i wpis kolejki
    W->>D: Pobierz oczekującą wiadomość
    W->>E: Wyślij link weryfikacyjny
    E-->>K: Wiadomość z linkiem
    K->>B: Otwarcie strony i POST auth/verify-email
    B->>D: Sprawdź ważność i jednorazowość
    alt Token ważny
      B->>D: Zużyj token i aktywuj konto
      B-->>K: Można się zalogować
    else Błędny lub wygasły
      B-->>K: Odrzucenie, możliwość ponownej wysyłki
    end
```

## 2. Logowanie i odświeżenie

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    A->>B: POST auth/login
    B->>D: Sprawdź limity, konto i skrót hasła
    alt Poprawne dane istniejącego konta
      B->>D: Zapisz skrót tokenu odświeżania
      B-->>A: Token dostępu i odświeżania
      A->>B: GET users/me
      B-->>A: Rola i stan weryfikacji
      A->>B: GET users/me/dashboard lub admin/dashboard
      B-->>A: Panel lub odmowa dostępu
      A->>B: POST auth/refresh
      B->>D: Rotacja tokenu sesji
      B-->>A: Nowa para tokenów
    else Odmowa
      B-->>A: Błąd logowania
    end
```

## 3. Złożenie zamówienia

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    A->>B: POST calendar/generate-dates
    B-->>A: Dostępne daty
    A->>B: POST orders/quote z adresem i wariantem
    B->>D: Sprawdź menu, saldo i adres, zapisz wycenę
    B-->>A: Cena, identyfikator i termin ważności
    A->>B: POST orders z kluczem ponowienia
    B->>D: Ponowna kontrola i zapis dni oraz porcji
    alt Kwota do zapłaty dodatnia
      B-->>A: PENDING_PAYMENT
    else Całość pokryta punktami
      B-->>A: ACTIVE
    end
```

## 4. Przelewy24 Sandbox

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    participant P as P24 Sandbox
    A->>B: POST payments/create
    B->>D: Utwórz próbę z identyfikatorem sesji
    B->>P: Zarejestruj kwotę i adres powiadomienia
    P-->>B: Token płatności
    B-->>A: Adres przekierowania
    A->>P: Otwórz płatność w przeglądarce
    P->>B: POST payments/przelewy24/callback
    B->>B: Sprawdź podpis, sesję, kwotę i walutę
    B->>P: Zweryfikuj transakcję
    P-->>B: Wynik
    alt Potwierdzona na czas
      B->>D: VERIFIED i rozliczenie zakupu albo zmiany
    else Potwierdzona po terminie
      B->>D: REVIEW bez automatycznej aktywacji
    end
    A->>B: GET payments/{id}/status
    B-->>A: Aktualny stan, możliwe dalsze oczekiwanie
```

## 5. Anulowanie dostawy

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    A->>B: Wycena anulowania wybranej daty
    B->>D: Odczytaj wersję, blokady i finansowanie
    B-->>A: Zwrot i identyfikator wyceny
    A->>B: Potwierdź anulowanie
    B->>D: Zablokuj dane i sprawdź wersję
    alt Dzień nadal dostępny
      B->>D: CANCELLED, historia, zwrot i powiadomienie
      B-->>A: Nowa wersja i kwota zwrotu
    else Konflikt
      B-->>A: Odśwież szczegóły dostawy
    end
```

## 6. Zmiana diety

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    participant P as P24 Sandbox
    A->>B: POST modification-quote z wersją i wariantem
    B->>D: Pobierz porcje i rabat zakupu
    B-->>A: Nowe menu i różnica
    A->>B: POST modify z identyfikatorem wyceny
    alt Potrzebna dopłata pieniężna
      B->>D: Zapisz PENDING_PAYMENT bez zmiany dnia
      B-->>A: Przejdź do płatności
      P->>B: Powiadomienie podlegające weryfikacji
      B->>D: Po weryfikacji zastosuj zmianę, jeśli nadal możliwa
    else Bez dopłaty pieniężnej
      B->>D: Zmień porcje, rozlicz punkty i zapisz historię
    end
    A->>B: Odczytaj bieżącą dostawę
    B-->>A: Obowiązujące menu
```

## 7. Wykorzystanie punktów

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    participant W as Worker
    A->>B: GET loyalty/wallet
    B->>D: Suma ważnych partii minus blokady
    B-->>A: Dostępne jednostki
    A->>B: Wyceń zakup z punktami
    B-->>A: Kwota po odjęciu punktów
    A->>B: Potwierdź zakup
    B->>D: Blokada portfela, dobór FEFO i rezerwacja
    alt Całość rozliczona lub płatność potwierdzona
      B->>D: SPEND, CONSUMED i finansowanie porcji
    else Upłynął termin
      W->>D: Zwolnij blokadę i rozlicz wygasłe partie
    end
```

## 8. Przedłużenie diety

```mermaid
sequenceDiagram
    participant K as Użytkownik
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    participant W as Worker
    participant E as Poczta
    W->>D: Znajdź ostatni zaplanowany dzień za trzy dni
    W->>D: Dodaj ofertę do kolejki
    W->>E: Wyślij link lub kod
    W->>D: Zapisz ofertę z terminem ważności
    E-->>K: Wiadomość z rabatem
    K->>A: Otwórz ofertę i zaloguj się
    A->>B: POST promotions/validate
    B->>D: Sprawdź właściciela, ważność i wykorzystanie
    B-->>A: Warunki przedłużenia
    A->>B: Wyceń nowy zakup
    B-->>A: Korzystniejszy rabat bez sumowania
```

## 9. Zapotrzebowanie kuchni

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    A->>B: GET admin/ingredient-demand z okresem
    B->>B: Wymagaj roli ADMIN
    B->>D: Opłacone dni i włączone porcje
    D-->>B: Liczniki diet i sumy gramów składników
    B->>B: Filtr kategorii i przeliczenie jednostek
    B-->>A: Strona wyników i kursor
    A->>B: GET admin/ingredient-demand/export
    B->>D: Przelicz pełny zakres z filtrami
    B-->>A: CSV wszystkich pasujących pozycji
```
