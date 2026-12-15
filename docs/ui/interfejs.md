# Interfejs Androida

[MainActivity.kt](../../mobile/app/src/main/java/pl/dietaudzika/app/MainActivity.kt) otwiera [DietaApp.kt](../../mobile/app/src/main/java/pl/dietaudzika/app/presentation/DietaApp.kt), gdzie zdefiniowano zakładki, polskie etykiety i palety Material 3. [MainNavigation.kt](../../mobile/app/src/main/java/pl/dietaudzika/app/navigation/MainNavigation.kt) określa trasy dla poszczególnych ról. Znak dzika łączy ekran startowy z nagłówkiem. Fotografia otwierająca prezentuje potrawę, a miniatury w katalogu ułatwiają rozpoznanie oferty. Informacje o cenie, porcji i statusie są przekazywane również tekstem.

## Palety

| Rola | Dzienny | Nocny |
|---|---|---|
| Główna akcja | `#294B36` | `#B1D3AE` |
| Tło i powierzchnia | `#F7F4EC` | `#101C24` |
| Tekst na powierzchni | `#202A23` | `#EEEDE4` |
| Powierzchnia pomocnicza | `#E5E9DD` | `#203238` |
| Akcent pomocniczy | `#805721` | `#DFB16B` |
| Kontener główny | `#DDE8D8` | `#304C49` |

W trybie dziennym ciemna zieleń wyróżnia akcje na kremowym tle. W nocnym jaśniejsze akcenty i tekst kontrastują z granatowym tłem. **Profil** pozwala też przyjąć ustawienie systemowe. Dla kolorów z kodu obliczono kontrast głównego tekstu z tłem oraz etykiety z tłem głównego przycisku. W motywie dziennym wynosi on odpowiednio 13,48:1 i 9,75:1, a w nocnym 14,72:1 i 10,55:1. Pozostałe kombinacje kolorów i obsługa przez czytnik ekranu wymagają osobnego sprawdzenia.

## Mapa nawigacji

```mermaid
flowchart TD
  S[Ekran startowy] --> G{Sesja i rola}
  G -->|Gość| B[Powitanie]
  B --> U
  B -->|Jawny wybór| D[Demo lokalne]
  D --> L[Szkic i dostawy przykładowe]
  G -->|Klient| K[Katalog lub aktywne zamówienia]
  K --> Z[Wariant i liczba dni]
  Z --> T[Daty i adres]
  T --> Q[Wycena, punkty i potwierdzenie]
  Q --> P[Status płatności]
  K --> H[Historia i szczegóły dni]
  H --> M[Zmiana lub anulowanie]
  H --> Z
  K --> O[Przedłużenie]
  O --> Z
  K --> W[Leśna skarbonka]
  G -->|Administrator| A[Centrum dowodzenia dzika]
  A --> R[Klienci, statystyki, zamówienia]
  A --> X[Dostawy i płatności]
  A --> Y[Produkcja i zapotrzebowanie CSV]
  S --> F[Profil]
  F --> U[Rejestracja, sesja, dane konta i wygląd]
```

Mapa pokazuje ścieżki funkcjonalne. Ekran powitalny rozdziela logowanie, rejestrację i lokalne demo. Zweryfikowany klient ma zakładki Start, Diety, Kalendarz, Punkty i Profil. Administrator ma Start, Zamówienia, Klientów i Profil. Przed weryfikacją dostępny jest ograniczony panel z możliwością ponownej wysyłki linku. Pasek jest ukryty podczas logowania, rejestracji, konfiguracji zakupu i płatności.

## Powiązanie ekranów z kodem

Wszystkie podane moduły znajdują się w [źródłach klienta](../../mobile/app/src/main/java/pl/dietaudzika/app).

| Ścieżka z rozdziału 8 | Implementacja |
|---|---|
| Start, powitanie, pomoc, ustawienia wyglądu | AndroidManifest.xml, zasoby themes.xml, MainActivity.kt, DietaApp.kt, MainNavigation.kt, AppIdentity.kt |
| Konto, logowanie, rejestracja i aktywacja | SessionPanel.kt, RegistrationScreen.kt, AccountLinkActivity.kt, AccountHome.kt |
| Zapomniane hasło, reset, zmiana hasła lub e-maila, usunięcie konta | PasswordForm.kt, EmailChangeForm.kt, DeleteAccountForm.kt |
| Katalog, szczegóły, liczba dni, kaloryczność i oferta przedłużenia | AccountCatalog.kt, HomeData.kt, RenewalScreen.kt |
| Adres, daty, wycena i punkty przy zakupie | AddressBook.kt, CheckoutDelivery.kt, CheckoutReview.kt |
| Przekierowanie, status płatności i potwierdzenie | SandboxPayment.kt, CheckoutConfirmation.kt |
| Panel diet, kalendarz, jadłospis, szczegóły dnia i posiłku, historia zakupów | AccountHome.kt, AccountCalendar.kt, OrderHistory.kt, MealDetails.kt |
| Zmiany diety, posiłku, adresu i anulowanie | DeliveryChanges.kt, BatchChanges.kt, BatchCancellation.kt |
| Portfel, terminy i transakcje | AccountWallet.kt |
| Administrator, klienci, zamówienia, dostawy, adresy i statystyki | AccountHome.kt, AdminOrders.kt, AdminCustomers.kt, AdminDeliveries.kt, AdminStatistics.kt, AdminPayments.kt |
| Raporty dla kuchni | KitchenDemand.kt, ProductionReport.kt |

Systemowy ekran startowy korzysta z trybu urządzenia. Po załadowaniu ustawień Compose korzysta z wyboru w Preferences DataStore. Migracja przenosi wyłącznie klucz motywu ze starszych preferencji. Szkic pozostaje lokalny w demo. Katalog i kalendarz klienta można odświeżyć gestem lub przyciskiem. Kalendarz zakupu wyjaśnia blokadę po dotknięciu przekreślonej daty, korzystając z odpowiedzi FastAPI.

## Komponenty i stany

- Górny pasek pokazuje logo, tytuł i powrót na podstronach. Etykieta „Wersja demo” odróżnia symulację gościa.
- Karty katalogu łączą ilustrację, opis i cenę. Konfigurator prowadzi przez wariant, liczbę dni, kalendarz, adres i podsumowanie.
- Szczegóły dostawy grupują posiłki, skład i wartości odżywcze. Ekran zmiany pokazuje skutki finansowe przed potwierdzeniem.
- Skarbonka oddziela saldo od zarezerwowanych środków, partii i historii. Panel administracyjny łączy filtry okresu, listy oraz szczegóły obiektów.
- Do odbioru na urządzeniu pozostają stany bez danych, ładowanie, błędy sieciowe, powrót z przeglądarki i odtworzenie ekranu dla ścieżek z API.

## Materiały wizualne

Poniższe zrzuty pochodzą z wcześniejszego etapu demonstracyjnego. Nie potwierdzają działania obecnego klienta z serwerem.

| Start | Dostawa | Zmiana diety |
|---|---|---|
| ![Ekran startowy](start.png) | ![Szczegóły dostawy](dostawa.png) | ![Wycena zmiany](zmiana-diety.png) |

W [katalogu diet](../../mobile/app/src/main/java/pl/dietaudzika/app/presentation/AccountCatalog.kt) Coil pobiera ilustracje o znanych nazwach z katalogu `/assets/` skonfigurowanego serwera. Podczas ładowania i po błędzie ekran pokazuje dołączoną do aplikacji kopię danej ilustracji. Nieznane nazwy są pomijane.

[Rejestr grafik](grafiki.md) wskazuje pochodzenie autorskiego wektora i wygenerowanych ilustracji. Repozytorium nie podaje osobnej licencji na ich redystrybucję. Ikony Material pochodzą z zależności Compose wskazanej w [konfiguracji Androida](../../mobile/app/build.gradle.kts). Przy dystrybucji należy zachować informacje licencyjne zależności.

## Odbiór przy tekście 150%

Na emulatorze Medium Phone z Androidem 17 klient korzysta z lokalnego FastAPI i PostgreSQL. Każdy motyw ma własną bazę z tymi samymi danymi początkowymi. Na planszach górny rząd pokazuje start klienta, portfel i wybór terminu dostawy. W dolnym rzędzie widać rozliczenie zamówienia, statystyki administratora i raport kuchni.

| Motyw dzienny | Motyw nocny |
|---|---|
| [![Sześć ekranów w motywie dziennym](odbior-day.png)](odbior-day.png) | [![Sześć ekranów w motywie nocnym](odbior-night.png)](odbior-night.png) |

Pełnowymiarowe obrazy zapisuje [scenariusz odbiorowy](../testy.md#odbiór-wizualny-androida).

## Formularze na telefonie o szerokości 320 dp

Emulator miał ekran 640 × 1136 px, gęstość 320 dpi i tekst powiększony do 150%. Przy odzyskiwaniu konta niepoprawny e-mail blokował wysłanie prośby. Po korekcie serwer przyjął żądanie, a aplikacja potwierdziła je po polsku. W rejestracji sprawdzono też rozbieżne hasła i zniknięcie komunikatu po poprawieniu powtórzenia.

W zamówieniu wpisanie 366 dni blokowało wycenę. Zmiana na jeden dzień otwierała wybór dostawy. Wpisanie 999 punktów przekraczało limit wyceny 49,00 pkt. Przycisk „Użyj maksimum” ustawiał dozwoloną kwotę i umożliwiał przeliczenie oraz potwierdzenie zamówienia.

[![Cztery formularze przy tekście 150% w motywie dziennym i nocnym](formularze-320dp.png)](formularze-320dp.png)

Na tej szerokości zakładka „Zamówienia” administratora dostaje więcej miejsca. Test odczytuje układ tekstu w Compose i sprawdza, czy nazwa każdej z czterech zakładek mieści się w jednym wierszu.

## Zmiana dostawy i przedłużenie

Na ekranie Medium Phone z tekstem 150% klient otworzył dzisiejszą dostawę po terminie zmian. Dla przyszłej dostawy zatwierdził zmianę z 2000 na 1500 kcal. Cena dnia spadła z 85,00 zł do 77,00 zł. W historii pojawiła się zmiana kaloryczności, a w portfelu zwrot 8,00 pkt.

Kod z wiadomości Mailpit wpisano w formularzu przedłużenia. Aplikacja pokazała rabat 10%, termin ważności i najwcześniejszą datę dostawy. Cena nowego zamówienia spadła z 49,00 zł do 44,10 zł. Po opłaceniu go punktami saldo wyniosło 83,90 pkt. Ponowne użycie tego samego kodu zakończyło się odmową.

[![Blokada zmian, wycena, oferta i zastosowany rabat w obu motywach](zmiana-przedluzenie.png)](zmiana-przedluzenie.png)

## Zmiany grupowe przy tekście 150%

Na emulatorze Androida 17 sprawdzono oba motywy. Dwie zmiany z 2000 na 2250 kcal wymagały 8,00 zł dopłaty. Po powrocie do zamówienia i ponownym wejściu ekran nadal pokazywał oba dni i termin płatności. Odtworzenie aktywności pozostawiło możliwość wznowienia. Anulowanie dwóch innych dostaw zwróciło 170,00 pkt, po 85,00 pkt za każdą datę. W motywie nocnym dodatkowo sprawdzono historię operacji i wygasające partie. Wysłanie wpłaty do operatora wymaga konta P24 Sandbox.

| Widok | Motyw dzienny | Motyw nocny |
|---|---|---|
| Dopłata za dwie dostawy | [Zrzut](grupa-doplata-dzien.png) | [Zrzut](grupa-doplata-noc.png) |
| Potwierdzenie anulowania | [Zrzut](grupa-anulowanie-dzien.png) | [Zrzut](grupa-anulowanie-noc.png) |

Przy szerokości 320 dp filtry portfela przechodzą do kolejnego wiersza. Po tej zmianie powtórzono scenariusz przy tekstach 150%, odczytano wpis grupowego anulowania i przełączono widok na wygasające partie. [Historia portfela na ekranie 320 dp](historia-punktow-320dp.png)
