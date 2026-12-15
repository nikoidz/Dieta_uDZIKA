package pl.dietaudzika.app.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.checkoutMessage
import pl.dietaudzika.app.domain.*

internal data class CheckoutScreen(val owner: String, val visit: String)
internal data class CheckoutState(
    val screen: CheckoutScreen, val busy: Boolean = false, val generated: List<String>? = null,
    val quote: PurchaseQuote? = null, val error: String = "", val offer: ValidatedOffer? = null
)

@HiltViewModel
internal class CheckoutViewModel @Inject constructor(
    account: AccountRepository, catalog: CatalogRepository, private val checkout: CheckoutRepository
) : ViewModel() {
    val sessionId = account.sessionId
    val estimate = AccountRead(viewModelScope, sessionId, checkout::estimate)
    val profile = AccountRead(viewModelScope, sessionId) { owner, _: Unit -> account.profile(owner) }
    val addresses = AccountRead(viewModelScope, sessionId) { owner, _: Unit -> checkout.addresses(owner) }
    val calendar = AccountRead(viewModelScope, sessionId, checkout::availability)
    val diets = AccountRead(viewModelScope, sessionId) { _, exclude: String -> catalog.diets().filter { it.id != exclude } }
    val details = AccountRead(viewModelScope, sessionId) { _, id: String -> catalog.details(id) }
    private val current = MutableStateFlow<CheckoutState?>(null)
    val state = current.asStateFlow()
    private var job: Job? = null

    init {
        viewModelScope.launch {
            sessionId.collect { id ->
                listOf(addresses, calendar, diets, details, estimate, profile).forEach { it.discardOtherSessions(id) }
                if (current.value?.screen?.owner != id) {
                    job?.cancel()
                    current.value = null
                }
            }
        }
    }

    fun clear(screen: CheckoutScreen) {
        if (current.value?.screen == screen) {
            job?.cancel()
            current.value = null
        }
    }

    private fun execute(screen: CheckoutScreen, range: DateRange? = null, action: suspend (CheckoutState) -> CheckoutState) {
        val last = current.value?.takeIf { it.screen == screen } ?: CheckoutState(screen)
        if (last.busy || sessionId.value != screen.owner) return
        job?.cancel()
        current.value = last.copy(busy = true, error = "")
        job = viewModelScope.launch {
            val result = try { action(last) }
            catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                val message = if (range != null && e is AccountError && e.status == 422)
                    "Nie można wybrać dokładnie ${range.count} dostępnych dni w tym okresie. Zmień zakres lub pomijanie weekendów."
                else checkoutMessage(e)
                last.copy(error = message)
            }
            if (isActive && sessionId.value == screen.owner) current.value = result
        }
    }

    fun validateOffer(screen: CheckoutScreen, code: String) = execute(screen) {
        try {
            CheckoutState(screen, offer = checkout.validateOffer(screen.owner, code))
        } catch (e: AccountError) {
            CheckoutState(screen, error = e.detail ?: checkoutMessage(e))
        }
    }

    fun generate(screen: CheckoutScreen, range: DateRange) = execute(screen, range) {
        CheckoutState(screen, generated = checkout.generate(screen.owner, range))
    }

    fun price(screen: CheckoutScreen, selection: OrderSelection, units: Long) = execute(screen) { last ->
        when (val price = checkout.price(screen.owner, selection, units)) {
            is PriceResult.Invalid -> last.copy(error = price.reason)
            is PriceResult.Quoted -> CheckoutState(screen, quote = price.quote)
        }
    }
}
