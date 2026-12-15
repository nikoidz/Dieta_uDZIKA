package pl.dietaudzika.app.core

import java.io.IOException

internal class AccountError(val status: Int, val code: String? = null, val detail: String? = null) : IOException()

internal fun accountMessage(error: Exception, loggingIn: Boolean = false): String = when {
    error is AccountError && error.status == 401 -> if (loggingIn) "Niepoprawny e-mail lub hasło." else "Sesja wygasła. Zaloguj się ponownie."
    error is AccountError && error.status == 403 -> "Brak dostępu do tych danych."
    error is AccountError && error.status == 404 -> "Wybrane dane są już niedostępne."
    error is AccountError && error.status >= 500 -> "Serwer jest chwilowo niedostępny. Spróbuj ponownie później."
    error is AccountError && error.status in setOf(400, 422) -> "Sprawdź poprawność danych."
    error is AccountError && error.status == 429 -> "Zbyt wiele prób. Spróbuj ponownie później."
    error is java.net.UnknownHostException || error is java.net.ConnectException || error is java.net.NoRouteToHostException ->
        "Brak połączenia z serwerem. Sprawdź dostęp do internetu i spróbuj ponownie."
    error is java.net.SocketTimeoutException -> "Serwer nie odpowiedział na czas. Spróbuj ponownie."
    error is com.squareup.moshi.JsonDataException || error is org.json.JSONException ->
        "Nie udało się odczytać danych z serwera. Spróbuj ponownie."
    error is java.security.GeneralSecurityException -> "Nie udało się otworzyć bezpiecznego magazynu sesji."
    else -> "Nie udało się połączyć z kontem. Sprawdź połączenie i spróbuj ponownie."
}

internal fun checkoutMessage(e: Exception): String = when ((e as? AccountError)?.code) {
    "POINTS_UNAVAILABLE" -> "Saldo punktów się zmieniło. Odśwież saldo i wycenę."
    "POINTS_EXCEED_PRICE" -> "Wartość punktów przekracza cenę po rabacie."
    "QUOTE_CHANGED", "QUOTE_EXPIRED" -> "Warunki wyceny zmieniły się lub minął jej termin ważności. Pobierz nową wycenę."
    "QUOTE_ALREADY_USED" -> "Zamówienie dla tej wyceny zostało już złożone."
    "INVALID_DATES" -> "Wybrane daty są już niedostępne. Wróć do wyboru terminów."
    else -> accountMessage(e)
}
