package pl.dietaudzika.app.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.launch
import pl.dietaudzika.app.domain.AccountRepository
import pl.dietaudzika.app.domain.HistoryRepository

@HiltViewModel
internal class HistoryViewModel @Inject constructor(
    account: AccountRepository, history: HistoryRepository
) : ViewModel() {
    val orders = AccountRead(viewModelScope, account.sessionId, history::orders)
    val details = AccountRead(viewModelScope, account.sessionId, history::order)
    val days = AccountRead(viewModelScope, account.sessionId, history::days)
    val lots = AccountRead(viewModelScope, account.sessionId, history::lots)
    val operations = AccountRead(viewModelScope, account.sessionId, history::operations)
    val purchases = AccountRead(viewModelScope, account.sessionId) { owner, _: Unit -> history.purchases(owner) }

    init {
        viewModelScope.launch {
            account.sessionId.collect { owner ->
                listOf(orders, details, days, lots, operations, purchases).forEach { it.discardOtherSessions(owner) }
            }
        }
    }
}
