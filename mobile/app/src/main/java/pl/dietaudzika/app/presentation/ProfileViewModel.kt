package pl.dietaudzika.app.presentation

import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import java.util.UUID
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.accountMessage
import pl.dietaudzika.app.domain.*

internal data class FormState(
    val visit: String, val busy: Boolean = false, val message: String = "",
    val done: Boolean = false, val next: Boolean = false
)

@HiltViewModel
internal class ProfileViewModel @Inject constructor(
    account: AccountRepository, private val profile: ProfileRepository
) : ViewModel() {
    private val session = account.sessionId
    private val current = MutableStateFlow<FormState?>(null)
    val state = current.asStateFlow()
    private val completed = MutableStateFlow("")
    val signedOutMessage = completed.asStateFlow()

    init {
        viewModelScope.launch {
            session.collect { id ->
                if (id != null) completed.value = ""
                if (current.value?.busy != true && current.value?.done != true) current.value = null
            }
        }
    }

    fun clear(visit: String) {
        if (current.value?.visit == visit && current.value?.busy != true) current.value = null
    }
    fun acknowledge() { completed.value = "" }

    private fun submit(visit: String, endsSession: Boolean = false,
                       error: (Exception) -> String = { accountMessage(it) },
                       work: suspend (String?) -> FormState) {
        if (current.value?.busy == true) return
        val owner = session.value
        current.value = FormState(visit, busy = true)
        viewModelScope.launch {
            val result = try { work(owner) }
            catch (e: CancellationException) { throw e }
            catch (e: Exception) { FormState(visit, message = error(e)) }
            val closed = endsSession && owner != null && session.value == null && result.done
            if (closed) completed.value = result.message
            current.value = result.takeIf { session.value == owner || closed }
        }
    }

    fun register(visit: String, resend: Boolean, email: String, first: String, last: String,
                 birth: String, password: String, consent: Boolean) = submit(visit) {
        val status = if (resend) profile.resend(email) else profile.register(email, first, last, birth, password, consent)
        when (status) {
            202 -> FormState(visit, message = "Sprawdź skrzynkę. Jeśli adres wymaga potwierdzenia, otrzymasz link ważny przez 24 godziny.", next = true)
            422 -> FormState(visit, message = "Sprawdź poprawność danych w formularzu.")
            429 -> FormState(visit, message = "Zbyt wiele prób. Spróbuj ponownie później.")
            else -> FormState(visit, message = "Serwer jest chwilowo niedostępny. Spróbuj ponownie.")
        }
    }

    fun verify(visit: String, token: String) = submit(visit) {
        when (profile.verify(token)) {
            204 -> FormState(visit, done = true, message = "Adres potwierdzony. Twoje konto jest aktywne. Wróć do aplikacji i zaloguj się lub odśwież panel.")
            422 -> FormState(visit, done = true, message = "Link wygasł, został użyty lub jest nieprawidłowy. W rejestracji możesz poprosić o nowy link.")
            429 -> FormState(visit, message = "Zbyt wiele prób. Spróbuj ponownie później.")
            else -> FormState(visit, message = "Serwer jest chwilowo niedostępny. Spróbuj ponownie.")
        }
    }

    fun password(visit: String, action: PasswordAction, email: String, token: String,
                 current: String, replacement: String) = submit(visit, action == PasswordAction.CHANGE, { e ->
        when {
            e is AccountError && e.status == 403 -> "Aktualne hasło jest niepoprawne."
            e is AccountError && e.status == 422 && action == PasswordAction.RESET -> "Link jest nieważny, został już użyty lub wygasł. Poproś o nowy."
            else -> accountMessage(e)
        }
    }) { owner ->
        when (action) {
            PasswordAction.FORGOT -> profile.forgot(email)
            PasswordAction.CHANGE -> profile.change(owner ?: throw AccountError(401), current, replacement)
            PasswordAction.RESET -> profile.reset(token, replacement)
        }
        FormState(visit, done = true, message = if (action == PasswordAction.FORGOT)
            "Jeśli istnieje konto z tym adresem, otrzymasz link ważny przez 30 minut."
            else "Hasło zostało zmienione. Zaloguj się nowym hasłem.")
    }

    fun email(visit: String, confirming: Boolean, email: String, password: String, code: String) =
        submit(visit, confirming, { e ->
            when {
                e is AccountError && e.status == 403 -> "Aktualne hasło jest niepoprawne."
                e is AccountError && e.status == 422 && confirming -> "Nie można potwierdzić zmiany. Sprawdź konto, dostępność adresu i najnowszy link."
                e is AccountError && e.status == 422 -> "Nie można użyć tego adresu e-mail."
                else -> accountMessage(e)
            }
        }) { owner ->
            if (owner == null) throw AccountError(401)
            if (confirming) {
                profile.confirmEmail(owner, code)
                FormState(visit, done = true, message = "Adres e-mail został zmieniony. Zaloguj się nowym adresem.")
            } else {
                profile.requestEmail(owner, email, password)
                FormState(visit, next = true, message = "Wysłano prośbę o potwierdzenie na ${email.trim()}. Otwórz najnowszy link w ciągu 24 godzin.")
            }
        }

    fun delete(visit: String, password: String) = submit(visit, true, { e ->
        when {
            e is AccountError && e.code == "ACTIVE_ORDERS" -> "Masz aktywne zamówienia. Możesz usunąć konto po ich zakończeniu."
            e is AccountError && e.status == 409 -> "Masz nierozliczone transakcje. Możesz usunąć konto po ich rozliczeniu."
            e is AccountError && e.status == 403 -> "Aktualne hasło jest niepoprawne."
            e is java.io.IOException && e !is AccountError -> "Nie udało się potwierdzić wyniku. Sprawdź połączenie i stan konta."
            else -> accountMessage(e)
        }
    }) { owner ->
        profile.delete(owner ?: throw AccountError(401), password)
        FormState(visit, done = true, message = "Konto zostało usunięte.")
    }
}

@Composable
internal fun ProfileViewModel.formState(): FormState {
    val visit = rememberSaveable { UUID.randomUUID().toString() }
    val result by state.collectAsStateWithLifecycle()
    return result?.takeIf { it.visit == visit } ?: FormState(visit, busy = result?.busy == true)
}
