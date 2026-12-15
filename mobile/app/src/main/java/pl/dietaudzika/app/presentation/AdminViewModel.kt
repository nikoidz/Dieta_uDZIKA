package pl.dietaudzika.app.presentation

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.domain.*

internal data class ReturnState(val owner: String, val id: String, val busy: Boolean, val message: String = "")

internal data class ExportState(val owner: String, val query: String, val busy: Boolean, val message: String = "")

@HiltViewModel
internal class AdminViewModel @Inject constructor(
    account: AccountRepository, private val admin: AdminRepository
) : ViewModel() {
    val sessionId = account.sessionId
    val customers = AccountRead(viewModelScope, sessionId, admin::customers)
    val orders = AccountRead(viewModelScope, sessionId, admin::orders)
    val payments = AccountRead(viewModelScope, sessionId, admin::payments)
    val dispatch = AccountRead(viewModelScope, sessionId, admin::dispatch)
    val production = AccountRead(viewModelScope, sessionId, admin::production)
    val customer = AccountRead(viewModelScope, sessionId, admin::customer)
    val order = AccountRead(viewModelScope, sessionId, admin::order)
    val delivery = AccountRead(viewModelScope, sessionId, admin::delivery)
    val kitchen = AccountRead(viewModelScope, sessionId, admin::kitchen)
    private val output = MutableStateFlow<ExportState?>(null)
    val exportState = output.asStateFlow()
    private var job: Job? = null
    private var reconciliation: Job? = null
    private val lastReturn = MutableStateFlow<ReturnState?>(null)
    val returnState = lastReturn.asStateFlow()

    init {
        viewModelScope.launch {
            sessionId.collect { id ->
                listOf(customers, orders, payments, dispatch, production, customer, order, delivery, kitchen).forEach { it.discardOtherSessions(id) }
                if (lastReturn.value?.owner != id) {
                    reconciliation?.cancel()
                    lastReturn.value = null
                }
                if (output.value?.owner != id) {
                    job?.cancel()
                    output.value = null
                }
            }
        }
    }

    fun confirmReturn(owner: String, payment: ReviewedPayment) {
        if (owner != sessionId.value || lastReturn.value?.busy == true) return
        lastReturn.value = ReturnState(owner, payment.id, true)
        reconciliation = viewModelScope.launch {
            val message = try {
                admin.confirmReturn(owner, payment)
                if (!isActive || sessionId.value != owner) return@launch
                payments.state.value?.first?.takeIf { it.input.filter.startsWith("admin/payments?") }
                    ?.let { payments.load(it, retry = true) }
                order.state.value?.first?.takeIf { it.input.startsWith("admin/orders/") }
                    ?.let { order.load(it, retry = true) }
                "Sandbox potwierdził zwrot. Rozliczenie zostało zapisane."
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                when ((e as? AccountError)?.code) {
                    "RETURN_NOT_CONFIRMED" -> "Sandbox nie potwierdził zwrotu tej wpłaty."
                    "PAYMENT_NOT_IN_REVIEW" -> "Wpłata nie oczekuje na rozpatrzenie. Odśwież dane."
                    "P24_UNAVAILABLE" -> "Przelewy24 Sandbox jest chwilowo niedostępne."
                    else -> "Nie udało się potwierdzić wyniku. Odśwież status przed ponowną próbą."
                }
            }
            if (isActive && sessionId.value == owner) lastReturn.value = ReturnState(owner, payment.id, false, message)
        }
    }

    fun export(owner: String, query: String, destination: Uri) {
        if (sessionId.value != owner || output.value?.busy == true || query.isBlank()) return
        output.value = ExportState(owner, query, true)
        job = viewModelScope.launch {
            val message = try {
                admin.export(owner, query, destination)
                "Zapisano plik CSV."
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { (e as? AccountError)?.detail ?: "Nie udało się zapisać zestawienia CSV." }
            if (isActive && sessionId.value == owner) output.value = ExportState(owner, query, false, message)
        }
    }
}
