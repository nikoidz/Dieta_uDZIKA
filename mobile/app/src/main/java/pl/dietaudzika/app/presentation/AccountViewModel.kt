package pl.dietaudzika.app.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.*
import pl.dietaudzika.app.domain.*

internal data class ReadKey<K>(val owner: String, val screen: String, val input: K, val refresh: Int)

// Jedno miejsce na wynik danej sekcji. Nowe kryteria zastępują poprzedni odczyt.
internal class AccountRead<K, T : Any>(
    private val scope: CoroutineScope,
    val sessionId: StateFlow<String?>,
    private val fetch: suspend (String, K) -> T
) {
    private val result = MutableStateFlow<Pair<ReadKey<K>, LoadState<T>>?>(null)
    val state = result.asStateFlow()
    private var job: Job? = null

    fun load(key: ReadKey<K>, retry: Boolean = false) {
        if (key.owner != sessionId.value || (!retry && result.value?.first == key)) return
        job?.cancel()
        result.value = key to LoadState.Loading
        job = scope.launch {
            val value = try {
                LoadState.Data(fetch(key.owner, key.input))
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { LoadState.Failed(loadMessage(e)) }
            if (isActive && sessionId.value == key.owner) result.value = key to value
        }
    }

    fun discardOtherSessions(owner: String?) {
        if (result.value?.first?.owner != owner) {
            job?.cancel()
            result.value = null
        }
    }
}

internal data class AccountAction(val busy: Boolean = false, val message: String = "", val loginFailed: Boolean = false)

@HiltViewModel
internal class AccountViewModel @Inject constructor(
    private val account: AccountRepository, catalog: CatalogRepository
) : ViewModel() {
    private fun <K, T : Any> read(fetch: suspend (String, K) -> T) =
        AccountRead(viewModelScope, account.sessionId, fetch)
    val profile = read { id, _: Unit -> account.profile(id) }
    val customer = read { id, _: Unit -> account.customer(id) }
    val admin = read { id, _: Unit -> account.admin(id) }
    val wallet = read { id, _: Unit -> account.wallet(id) }
    val diets = read { _, _: Unit -> catalog.diets() }
    val sales = read(account::sales)
    val menu = read(account::menu)
    val pending = read(account::pending)

    private val auth = MutableStateFlow(AccountAction())
    val authentication = auth.asStateFlow()
    val sessionExpired = account.sessionExpired
    private val verification = MutableStateFlow(AccountAction())
    val activation = verification.asStateFlow()
    private var resendJob: Job? = null

    init {
        viewModelScope.launch {
            account.sessionId.collect { owner ->
                listOf(profile, customer, admin, wallet, diets, sales, menu, pending)
                    .forEach { it.discardOtherSessions(owner) }
                resendJob?.cancel()
                verification.value = AccountAction()
                if (!auth.value.busy) auth.value = AccountAction()
            }
        }
    }

    fun clearMessage() {
        if (!auth.value.busy) auth.value = AccountAction()
    }

    fun login(email: String, password: String) {
        if (auth.value.busy || account.sessionId.value != null) return
        auth.value = AccountAction(busy = true)
        viewModelScope.launch {
            auth.value = try {
                account.login(email, password)
                AccountAction()
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { AccountAction(message = accountMessage(e, loggingIn = true), loginFailed = true) }
        }
    }

    fun logout() {
        if (auth.value.busy || account.sessionId.value == null) return
        auth.value = AccountAction(busy = true)
        viewModelScope.launch {
            val message = try {
                if (account.logout()) "Wylogowano z tego urządzenia."
                else "Wylogowano na urządzeniu. Aplikacja ponowi wylogowanie na serwerze po odzyskaniu połączenia."
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                if (account.sessionId.value != null) "Nie potwierdzono wylogowania. Spróbuj ponownie."
                else accountMessage(e)
            }
            auth.value = AccountAction(message = message)
        }
    }

    fun resend(profile: AccountProfile) {
        val owner = account.sessionId.value ?: return
        if (verification.value.busy || profile.verified) return
        verification.value = AccountAction(busy = true)
        resendJob = viewModelScope.launch {
            val message = try {
                when (account.resend(profile.email)) {
                    202 -> "Sprawdź skrzynkę i otwórz najnowszy link. Po potwierdzeniu odśwież dane."
                    429 -> "Zbyt wiele prób. Spróbuj ponownie później."
                    else -> "Nie udało się zlecić wysyłki. Spróbuj ponownie."
                }
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { loadMessage(e) }
            if (isActive && account.sessionId.value == owner) verification.value = AccountAction(message = message)
        }
    }
}
