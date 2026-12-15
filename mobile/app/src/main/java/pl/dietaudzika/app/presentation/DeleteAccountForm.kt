package pl.dietaudzika.app.presentation

import androidx.activity.compose.BackHandler
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.text.input.KeyboardType
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel

@Composable
internal fun DeleteAccountForm(email: String, close: (String) -> Unit) {
    val model: ProfileViewModel = hiltViewModel()
    val state = model.formState()
    val busy = state.busy
    var password by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf(false) }
    val notice = state.message
    LaunchedEffect(state.done) { if (state.done) close(state.message) }
    SectionTitle("Usuń konto")
    Text("Usunięcie konta zakończy sesje na wszystkich urządzeniach. Historia rozliczeń zostanie zanonimizowana.")
    AccountField("Aktualne hasło", password, !busy, KeyboardType.Password) { password = it }
    Primary(if (busy) "Usuwanie konta…" else "Przejdź do potwierdzenia", password.isNotEmpty() && !busy) {
        confirm = true
    }
    if (notice.isNotEmpty()) Text(notice)
    TextButton(enabled = !busy, onClick = { close("") }) { Text("Wróć do profilu") }
    BackHandler(enabled = !confirm) { if (!busy) close("") }
    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text("Trwale usunąć konto?") },
        text = { Text("Usuwasz konto $email. Tej operacji nie można cofnąć.") },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text("Anuluj") } },
        confirmButton = {
            TextButton(onClick = {
                val credential = password
                password = ""
                confirm = false
                model.delete(state.visit, credential)
            }) { Text("Usuń konto", color = MaterialTheme.colorScheme.error) }
        },
    )
}
