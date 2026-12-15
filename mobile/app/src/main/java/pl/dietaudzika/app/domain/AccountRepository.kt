package pl.dietaudzika.app.domain

import kotlinx.coroutines.flow.StateFlow

internal data class PendingOrder(val id: String, val number: String, val payable: Long)
internal data class PendingPage(val orders: List<PendingOrder>, val next: String?)
internal data class WalletSummary(val available: Long, val reserved: Long, val expiring: Long, val nextExpiry: String?, val availableValue: Long)

internal interface AccountRepository {
    val sessionId: StateFlow<String?>
    val sessionExpired: StateFlow<Boolean>
    suspend fun login(email: String, password: String)
    suspend fun logout(): Boolean
    suspend fun resend(email: String): Int
    suspend fun profile(owner: String): AccountProfile
    suspend fun customer(owner: String): CustomerHome
    suspend fun admin(owner: String): AdminHome
    suspend fun sales(owner: String, period: Pair<String, String>): SalesSummary
    suspend fun menu(owner: String, day: HomeDay): List<String>
    suspend fun pending(owner: String, cursor: String?): PendingPage
    suspend fun wallet(owner: String): WalletSummary
}
