package pl.dietaudzika.app.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.loadMessage
import pl.dietaudzika.app.domain.*

internal data class PaymentScreen(
    val owner: String, val visit: String, val target: PaymentTarget, val initial: String?, val due: Boolean
)
internal data class PaymentState(
    val screen: PaymentScreen,
    val id: String? = screen.initial,
    val attempt: PaymentAttempt? = null,
    val busy: Boolean = false,
    val error: String = "",
    val redirect: String? = null,
    val refresh: Boolean = false,
    val revision: Int = 0
)

@HiltViewModel
internal class PaymentViewModel @Inject constructor(
    account: AccountRepository, private val repository: SettlementRepository
) : ViewModel() {
    val sessionId = account.sessionId
    private val current = MutableStateFlow<PaymentState?>(null)
    val state = current.asStateFlow()
    private var command: Job? = null
    private var refreshed: Pair<String, String>? = null

    init {
        viewModelScope.launch {
            sessionId.collect { id ->
                if (current.value?.screen?.owner != id) {
                    command?.cancel()
                    current.value = null
                    refreshed = null
                }
            }
        }
    }

    fun attach(screen: PaymentScreen) {
        if (screen.owner != sessionId.value || current.value?.screen == screen) return
        command?.cancel()
        current.value = PaymentState(screen)
    }

    private fun active(screen: PaymentScreen) = current.value?.screen == screen && sessionId.value == screen.owner

    private fun message(e: Exception) = when {
        e is AccountError && e.code == "P24_UNAVAILABLE" -> "Przelewy24 Sandbox jest niedostępne. Ponów próbę później."
        e is AccountError && e.code == "POINTS_UNAVAILABLE" -> "Dostępne saldo punktów jest za niskie na ponowienie tej płatności."
        e is AccountError && e.status == 409 -> "Warunki płatności uległy zmianie. Odśwież status zamówienia."
        else -> loadMessage(e)
    }

    // Odpytywanie działa w zakresie RESUMED ekranu. Nie może nadpisać nowszego polecenia.
    suspend fun poll(screen: PaymentScreen, id: String, revision: Int) {
        while (active(screen)) {
            val before = current.value ?: return
            if (before.busy || before.id != id || before.revision != revision) return
            try {
                val result = repository.status(screen.owner, id)
                val latest = current.value ?: return
                if (!active(screen) || latest.busy || latest.id != id || latest.revision != revision) return
                require(result.id == id)
                val terminal = screen.due && result.state in setOf("VERIFIED", "EXPIRED")
                current.value = latest.copy(attempt = result, error = "",
                    refresh = latest.refresh || (terminal && refreshed != (id to result.state)))
                if (!screen.due || result.state != "PENDING") return
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                val latest = current.value ?: return
                if (active(screen) && latest.id == id && latest.revision == revision && !latest.busy)
                    current.value = latest.copy(error = message(e))
                return
            }
            delay(8_000)
        }
    }

    fun retry(screen: PaymentScreen) {
        val value = current.value ?: return
        if (active(screen) && !value.busy) current.value = value.copy(error = "", revision = value.revision + 1)
    }

    fun submit(screen: PaymentScreen, cancel: Boolean) {
        val value = current.value ?: return
        if (!active(screen) || !screen.due || value.busy) return
        if (cancel && (value.id == null || value.attempt?.state != "PENDING")) return
        if (!cancel && value.id != null && value.attempt?.state !in setOf("FAILED", "CANCELLED")) return
        val pending = value.copy(busy = true, error = "", redirect = null, revision = value.revision + 1)
        current.value = pending
        command = viewModelScope.launch {
            try {
                val result = if (cancel) repository.cancel(screen.owner, checkNotNull(value.id))
                    else repository.start(screen.owner, screen.target, value.id ?: screen.target.id)
                if (isActive && active(screen)) current.value = pending.copy(busy = false, id = result.id,
                    attempt = result, redirect = result.url.takeIf { !cancel && result.state == "PENDING" }, refresh = cancel)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                if (active(screen)) current.value = pending.copy(busy = false, error = message(e))
            }
        }
    }

    fun consume(screen: PaymentScreen) {
        val value = current.value ?: return
        if (!active(screen)) return
        if (value.refresh) value.attempt?.let { refreshed = it.id to it.state }
        current.value = value.copy(redirect = null, refresh = false)
    }
}
