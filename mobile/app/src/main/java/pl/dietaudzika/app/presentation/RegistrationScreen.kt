package pl.dietaudzika.app.presentation

import android.app.DatePickerDialog
import android.util.Patterns
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.time.LocalDate
import java.time.ZoneId
import pl.dietaudzika.app.R
import pl.dietaudzika.app.core.warsawToday

@Composable
internal fun AccountField(label: String, value: String, enabled: Boolean,
                         keyboard: KeyboardType = KeyboardType.Text, error: String? = null, edit: (String) -> Unit) {
    OutlinedTextField(value, edit, Modifier.fillMaxWidth(), enabled = enabled, singleLine = true,
        isError = error != null, supportingText = error?.let { { Text(it) } },
        label = { Text(label) }, keyboardOptions = KeyboardOptions(keyboardType = keyboard),
        visualTransformation = if (keyboard == KeyboardType.Password) PasswordVisualTransformation() else VisualTransformation.None)
}

@Composable
internal fun RegistrationScreen(login: () -> Unit) {
    val context = LocalContext.current
    val origin = context.getString(R.string.api_origin)
    val model: ProfileViewModel = hiltViewModel()
    val state = model.formState()
    val busy = state.busy
    var resend by rememberSaveable { mutableStateOf(false) }
    var first by rememberSaveable { mutableStateOf("") }
    var last by rememberSaveable { mutableStateOf("") }
    var email by rememberSaveable { mutableStateOf("") }
    var birth by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var repeated by remember { mutableStateOf("") }
    var consent by rememberSaveable { mutableStateOf(false) }
    val notice = state.message
    Heading(if (resend) "Potwierdzenie e-maila" else "Załóż konto")
    if (!resend) {
        AccountField("Imię", first, !busy) { first = it }
        AccountField("Nazwisko", last, !busy) { last = it }
        OutlinedButton(enabled = !busy, onClick = {
            val today = warsawToday()
            val initial = if (birth.isEmpty()) today.minusYears(18) else LocalDate.parse(birth)
            DatePickerDialog(context, { _, y, m, d -> birth = LocalDate.of(y, m + 1, d).toString() },
                initial.year, initial.monthValue - 1, initial.dayOfMonth).apply {
                datePicker.maxDate = today.plusDays(1).atStartOfDay(ZoneId.systemDefault()).toInstant().toEpochMilli() - 1
            }.show()
        }) { Text(if (birth.isEmpty()) "Wybierz datę urodzenia" else "Data urodzenia: $birth") }
    }
    val emailValid = Patterns.EMAIL_ADDRESS.matcher(email.trim()).matches()
    AccountField("Adres e-mail", email, !busy, KeyboardType.Email,
        error = if (email.isNotBlank() && !emailValid) "Podaj poprawny adres e-mail." else null) { email = it }
    val length = password.codePointCount(0, password.length)
    if (!resend) {
        AccountField("Hasło", password, !busy, KeyboardType.Password) { password = it }
        Text(when {
            length < 12 -> "Hasło wymaga co najmniej 12 znaków."
            length < 16 || password.toSet().size < 6 -> "Siła hasła: podstawowa. Kilka różnych słów wzmocni hasło."
            else -> "Siła hasła: mocne."
        })
        AccountField("Powtórz hasło", repeated, !busy, KeyboardType.Password) { repeated = it }
        if (repeated.isNotEmpty() && password != repeated) Text("Hasła muszą być jednakowe.")
        Text("Aplikacja służy do demonstracji cateringu. Płatności są symulowane w środowisku testowym.")
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(consent, { consent = it }, enabled = !busy)
            Text("Zapoznałem się z zasadami aplikacji demonstracyjnej.")
        }
    }
    val valid = emailValid && (resend ||
        (first.isNotBlank() && last.isNotBlank() && birth.isNotEmpty() && length in 12..1024 &&
            repeated == password && consent))
    if (origin.isBlank()) Text("W tej wersji aplikacji nie skonfigurowano adresu serwera.")
    if (notice.isNotEmpty()) Text(notice)
    Primary(if (busy) "Wysyłanie…" else if (resend) "Wyślij nowy link" else "Zarejestruj konto",
        valid && !busy && origin.isNotBlank()) {
        model.register(state.visit, resend, email, first, last, birth, password, consent)
        password = ""; repeated = ""
    }
    LaunchedEffect(state.next) { if (state.next) resend = true }
    if (resend) OutlinedButton(onClick = login, enabled = !busy) { Text("Przejdź do logowania") }
    TextButton(enabled = !busy, onClick = {
        resend = !resend; model.clear(state.visit); password = ""; repeated = ""
    }) { Text(if (resend) "Wróć do rejestracji" else "Mam konto i potrzebuję nowego linku") }
}
