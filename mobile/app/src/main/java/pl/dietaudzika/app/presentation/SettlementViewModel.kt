package pl.dietaudzika.app.presentation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.launch
import pl.dietaudzika.app.domain.*

@HiltViewModel
internal class SettlementViewModel @Inject constructor(
    account: AccountRepository, repository: SettlementRepository
) : ViewModel() {
    val days = AccountRead(viewModelScope, account.sessionId, repository::days)
    val day = AccountRead(viewModelScope, account.sessionId, repository::detail)
    val groupReceipt = AccountRead(viewModelScope, account.sessionId, repository::groupReceipt)
    val order = AccountRead(viewModelScope, account.sessionId, repository::order)
    val confirmation = AccountRead(viewModelScope, account.sessionId, repository::confirm)
    val profile = AccountRead(viewModelScope, account.sessionId) { owner, _: Unit -> account.profile(owner) }
    val balance = AccountRead(viewModelScope, account.sessionId) { owner, _: String -> account.wallet(owner).available }

    init {
        viewModelScope.launch {
            account.sessionId.collect { owner ->
                listOf(days, day, groupReceipt, order, confirmation, profile, balance)
                    .forEach { it.discardOtherSessions(owner) }
            }
        }
    }
}
