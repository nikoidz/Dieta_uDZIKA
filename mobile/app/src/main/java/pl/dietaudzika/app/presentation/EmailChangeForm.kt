package pl.dietaudzika.app.presentation

import android.util.Patterns
import androidx.activity.compose.BackHandler
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.text.input.KeyboardType
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel

@Composable
internal fun EmailChangeForm(linkToken: String? = null, close: (String) -> Unit) {
    val model: ProfileViewModel = hiltViewModel()
    val state = model.formState()
    val busy = state.busy
    var confirming by rememberSaveable { mutableStateOf(linkToken != null) }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var code by remember { mutableStateOf(linkToken.orEmpty()) }
    val notice = state.message
    SectionTitle(if (confirming) "Potwierdź nowy adres e-mail" else "Zmień adres e-mail")
    if (confirming) {
        if (linkToken == null) AccountField("Kod z wiadomości", code, !busy) { code = it.trim() }
        Text("Po zatwierdzeniu zaloguj się nowym adresem. Poprzednie sesje na wszystkich urządzeniach zostaną zakończone.")
    } else {
        AccountField("Nowy adres e-mail", email, !busy, KeyboardType.Email) { email = it }
        AccountField("Aktualne hasło", password, !busy, KeyboardType.Password) { password = it }
    }
    val valid = if (confirming) code.matches(Regex("[A-Za-z0-9_-]{43}"))
        else Patterns.EMAIL_ADDRESS.matcher(email.trim()).matches() && password.isNotEmpty()
    Primary(if (confirming) "Potwierdź zmianę" else "Wyślij link na nowy adres", valid && !busy) {
        model.email(state.visit, confirming, email, password, code)
        password = ""
    }
    LaunchedEffect(state) {
        if (state.done) close(state.message)
        else if (state.next) confirming = true
    }
    if (notice.isNotEmpty()) Text(notice)
    if (linkToken == null) TextButton(enabled = !busy, onClick = {
        confirming = !confirming; code = ""; password = ""; model.clear(state.visit)
    }) { Text(if (confirming) "Podaj adres ponownie" else "Mam kod z wiadomości") }
    TextButton(enabled = !busy, onClick = { close("") }) { Text("Wróć") }
    BackHandler { if (!busy) close("") }
}
