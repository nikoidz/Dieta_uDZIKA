package pl.dietaudzika.app.domain

internal data class DaySelection(val orderId: String, val cancel: Boolean)
internal data class Confirmation(val path: String, val quote: String)
internal sealed interface ConfirmationResult {
    data class Accepted(val receipt: ChangeReceipt) : ConfirmationResult
    data class Rejected(val message: String) : ConfirmationResult
}
internal data class PaymentTarget(val id: String, val modification: Boolean)
internal data class PaymentAttempt(val id: String, val state: String, val url: String?)
internal data class OrderReceiptData(
    val number: String, val count: Int, val status: String, val points: Long, val payable: Long, val paymentId: String?
)

internal interface SettlementRepository {
    suspend fun days(owner: String, selection: DaySelection): List<SelectableDay>
    suspend fun detail(owner: String, path: String): DeliveryDetail
    suspend fun groupReceipt(owner: String, path: String): GroupStatus
    suspend fun preview(owner: String, path: String, body: ChangeRequest): ChangeQuote
    suspend fun confirm(owner: String, ticket: Confirmation): ConfirmationResult
    suspend fun order(owner: String, id: String): OrderReceiptData
    suspend fun start(owner: String, target: PaymentTarget, key: String): PaymentAttempt
    suspend fun status(owner: String, id: String): PaymentAttempt
    suspend fun cancel(owner: String, id: String): PaymentAttempt
}
