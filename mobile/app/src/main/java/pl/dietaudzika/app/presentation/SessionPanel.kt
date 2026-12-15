package pl.dietaudzika.app.presentation

import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import pl.dietaudzika.app.data.AccountSession

@Composable
internal fun SessionPanel(session: AccountSession, register: () -> Unit) {
    val model: AccountViewModel = hiltViewModel()
    val login by session.sessionId.collectAsStateWithLifecycle()
    val signed = login != null
    val authentication by model.authentication.collectAsStateWithLifecycle()
    val expired by model.sessionExpired.collectAsStateWithLifecycle()
    val forms: ProfileViewModel = hiltViewModel()
    val completed by forms.signedOutMessage.collectAsStateWithLifecycle()
    val busy = authentication.busy
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var notice by remember { mutableStateOf("") }
    LaunchedEffect(signed, completed) {
        if (!signed && completed.isNotEmpty()) {
            notice = completed
            forms.acknowledge()
        }
    }
    var passwordForm by rememberSaveable { mutableStateOf<PasswordAction?>(null) }
    var emailForm by rememberSaveable { mutableStateOf(false) }
    var addressBook by rememberSaveable { mutableStateOf(false) }
    var deletionEmail by remember { mutableStateOf<String?>(null) }
    val action = passwordForm
    if (addressBook && signed) {
        AddressBook { addressBook = false }
        return
    }
    val selectedEmail = deletionEmail
    if (selectedEmail != null) {
        DeleteAccountForm(selectedEmail) { message ->
            deletionEmail = null
            if (session.sessionId.value == null) email = ""
            notice = message
        }
        return
    }
    if (emailForm) {
        EmailChangeForm { message -> emailForm = false; notice = message }
        return
    }
    if (action != null) {
        PasswordForm(session, action, initialEmail = email,
            close = { message -> passwordForm = null; notice = message })
        return
    }
    if (signed) {
        AccountSection(model.profile, Unit) { current ->
            Text(current.name)
            InfoRow("Adres e-mail", current.email)
            InfoRow("Data urodzenia", dateLabel(java.time.LocalDate.parse(current.birthDate)))
            InfoRow("Konto", if (current.admin) "Administrator" else "Klient")
            if (current.verified && !current.admin) OutlinedButton(enabled = !busy, onClick = { addressBook = true }) { Text("Adresy dostawy") }
            if (!current.verified) Text("Potwierdź adres e-mail, aby móc złożyć zamówienie.")
            TextButton(enabled = !busy, onClick = { deletionEmail = current.email; notice = "" }) {
                Text("Usuń konto", color = androidx.compose.material3.MaterialTheme.colorScheme.error)
            }
        }
        TextButton(enabled = !busy, onClick = { emailForm = true; notice = "" }) { Text("Zmień adres e-mail") }
        TextButton(enabled = !busy, onClick = { passwordForm = PasswordAction.CHANGE; notice = "" }) { Text("Zmień hasło") }
        OutlinedButton(enabled = !busy, onClick = { notice = ""; model.logout() }) { Text("Wyloguj się") }
    } else {
        if (expired && !busy && authentication.message.isEmpty() && notice.isEmpty()) {
            Text("Sesja wygasła. Zaloguj się ponownie, aby wrócić do swojego konta.")
        }
        AccountField("Adres e-mail", email, !busy, KeyboardType.Email) {
            email = it
            if (authentication.loginFailed) model.clearMessage()
        }
        AccountField("Hasło", password, !busy, KeyboardType.Password) {
            password = it
            if (authentication.loginFailed) model.clearMessage()
        }
        if (authentication.loginFailed && notice.isEmpty()) {
            Text(authentication.message, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                color = MaterialTheme.colorScheme.error)
        }
        if (session.origin.isBlank()) Text("Brak skonfigurowanego adresu serwera.")
        Primary("Zaloguj się", !busy && email.isNotBlank() && password.isNotEmpty() && session.origin.isNotBlank()) {
            val credential = password
            password = ""
            notice = ""
            model.login(email, credential)
        }
        TextButton(enabled = !busy, onClick = { password = ""; notice = ""; model.clearMessage(); passwordForm = PasswordAction.FORGOT }) { Text("Nie pamiętasz hasła?") }
        OutlinedButton(onClick = register, enabled = !busy) { Text("Załóż konto") }
    }
    if (notice.isNotEmpty()) Text(notice)
    else if (!authentication.loginFailed && authentication.message.isNotEmpty()) Text(authentication.message)
}
