package pl.dietaudzika.app

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import pl.dietaudzika.app.data.AccountSession
import pl.dietaudzika.app.presentation.EmailChangeForm
import pl.dietaudzika.app.presentation.Heading
import pl.dietaudzika.app.presentation.localApiReady
import pl.dietaudzika.app.presentation.PasswordAction
import pl.dietaudzika.app.presentation.PasswordForm
import pl.dietaudzika.app.presentation.Primary
import pl.dietaudzika.app.presentation.ProfileViewModel
import pl.dietaudzika.app.presentation.SectionTitle
import pl.dietaudzika.app.presentation.dayTheme
import pl.dietaudzika.app.presentation.formState
import pl.dietaudzika.app.presentation.nightTheme
import pl.dietaudzika.app.presentation.themeChoices

@AndroidEntryPoint
class AccountLinkActivity : ComponentActivity() {
    @Inject internal lateinit var session: AccountSession
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val origin = Uri.parse(session.origin)
        val link = intent.data
        val verification = link?.encodedPath == "/potwierdz-email"
        val emailChange = link?.encodedPath == "/zmiana-email"
        val token = link?.encodedFragment?.takeIf {
            intent.action == Intent.ACTION_VIEW && origin.scheme == "https" && link.scheme == "https" &&
                origin.encodedAuthority == link.encodedAuthority && (verification || emailChange || link.encodedPath == "/reset-hasla") &&
                link.encodedQuery == null && it.matches(Regex("[A-Za-z0-9_-]{43}"))
        }
        setContent {
            var message by rememberSaveable { mutableStateOf("") }
            val needsLogin = remember { emailChange && session.sessionId.value == null }
            val theme by remember { themeChoices() }.collectAsState("Systemowy")
            val dark = theme == "Nocny" || (theme == "Systemowy" && isSystemInDarkTheme())
            MaterialTheme(colorScheme = if (dark) nightTheme else dayTheme) {
                Surface(Modifier.fillMaxSize()) {
                    Column(Modifier.safeDrawingPadding().verticalScroll(rememberScrollState()).padding(20.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Heading("Dieta Udzika")
                        if (token != null && message.isEmpty() && !needsLogin && !localApiReady()) return@Column
                        if (message.isNotEmpty() || token == null || needsLogin) {
                            Text(message.ifEmpty {
                                if (token != null && needsLogin) "Zaloguj się w Profilu dotychczasowym adresem i ponownie otwórz ten link."
                                else "Otwórz pełny link z najnowszej wiadomości."
                            })
                            Primary("Zamknij") { finish() }
                        } else if (verification) {
                            VerifyAccount(token) { result ->
                                message = result
                                intent.data = null
                            }
                        } else if (emailChange) {
                            EmailChangeForm(linkToken = token) { result ->
                                if (result.isEmpty()) finish() else message = result
                            }
                        } else PasswordForm(session, PasswordAction.RESET, token) { result ->
                            if (result.isEmpty()) finish() else message = result
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun VerifyAccount(token: String, complete: (String) -> Unit) {
    val model: ProfileViewModel = hiltViewModel()
    val state = model.formState()
    val busy = state.busy
    val error = state.message
    LaunchedEffect(state.done) { if (state.done) complete(state.message) }
    SectionTitle("Potwierdzenie adresu e-mail")
    Text("Potwierdź adres, aby aktywować konto i zamawiać diety.")
    if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
    Primary(if (busy) "Potwierdzanie…" else "Potwierdź adres e-mail", !busy) {
        model.verify(state.visit, token)
    }
}
