package pl.dietaudzika.app.presentation

import android.util.Patterns
import androidx.activity.compose.BackHandler
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.text.input.KeyboardType
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.data.AccountSession

internal enum class PasswordAction { FORGOT, RESET, CHANGE }

@Composable
internal fun PasswordForm(session: AccountSession, action: PasswordAction, token: String = "",
                          initialEmail: String = "", close: (String) -> Unit) {
    val model: ProfileViewModel = hiltViewModel()
    val state = model.formState()
    val busy = state.busy
    var email by rememberSaveable { mutableStateOf(initialEmail) }
    var current by remember { mutableStateOf("") }
    var replacement by remember { mutableStateOf("") }
    var repeated by remember { mutableStateOf("") }
    val notice = state.message
    val forgot = action == PasswordAction.FORGOT
    val emailValid = Patterns.EMAIL_ADDRESS.matcher(email.trim()).matches()
    SectionTitle(if (forgot) "Odzyskaj dostęp do konta" else if (action == PasswordAction.CHANGE) "Zmień hasło" else "Ustaw nowe hasło")
    if (forgot) {
        Text("Podaj adres e-mail użyty przy rejestracji.")
        AccountField("Adres e-mail", email, !busy, KeyboardType.Email,
            error = if (email.isNotBlank() && !emailValid) "Podaj poprawny adres e-mail." else null) { email = it }
    } else {
        if (action == PasswordAction.CHANGE) AccountField("Aktualne hasło", current, !busy, KeyboardType.Password) { current = it }
        AccountField("Nowe hasło (minimum 12 znaków)", replacement, !busy, KeyboardType.Password) { replacement = it }
        AccountField("Powtórz nowe hasło", repeated, !busy, KeyboardType.Password) { repeated = it }
        if (repeated.isNotEmpty() && repeated != replacement) Text("Wpisane hasła różnią się.")
    }
    if (session.origin.isBlank()) Text("Brak skonfigurowanego adresu serwera.")
    val valid = if (forgot) emailValid
        else replacement.codePointCount(0, replacement.length) in 12..1024 && replacement == repeated &&
            (action != PasswordAction.CHANGE || current.isNotEmpty())
    Primary(if (forgot) "Wyślij link" else "Zapisz nowe hasło", valid && !busy && session.origin.isNotBlank()) {
        model.password(state.visit, action, email, token, current, replacement)
        current = ""; replacement = ""; repeated = ""
    }
    LaunchedEffect(state.done) { if (state.done) close(state.message) }
    if (notice.isNotEmpty()) Text(notice)
    TextButton(enabled = !busy, onClick = { close("") }) { Text("Wróć") }
    BackHandler { if (!busy) close("") }
}
