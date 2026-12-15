package pl.dietaudzika.app.domain

internal data class HistoryPage<T>(val items: List<T>, val next: String?)
internal data class PageRequest<K>(val filter: K, val cursor: String?)
internal data class PurchaseTotals(
    val paid: Long, val repeats: Long, val scheduled: Long, val completed: Long, val sandboxGrosz: Long
)
internal data class OrderRow(val id: String, val number: String, val diet: String, val kcal: Int, val created: String, val status: String)
internal data class DayRow(val id: String, val date: String, val status: String)
internal data class PointSource(val number: String?, val change: String?)
internal data class PointLot(val expires: String, val granted: String, val initial: Long, val balance: Long, val reserved: Long, val source: PointSource)
internal data class PointOperation(val type: String, val delta: Long, val occurred: String, val expires: String, val source: PointSource)
internal data class RenewalOffer(val id: String, val expires: String, val percent: Int)
internal data class OrderDetails(
    val row: OrderRow, val days: Int, val completed: Int, val cancelled: Int,
    val base: Long, val percent: Int, val discount: Long, val paid: Boolean, val spent: Long,
    val payments: Long, val credited: Long, val paymentStatus: String?, val payable: Long,
    val demo: Boolean, val available: Boolean, val offer: RenewalOffer?, val dietId: String, val variantId: String
)

internal interface HistoryRepository {
    suspend fun orders(owner: String, request: PageRequest<Unit>): HistoryPage<OrderRow>
    suspend fun order(owner: String, id: String): OrderDetails
    suspend fun days(owner: String, request: PageRequest<String>): HistoryPage<DayRow>
    suspend fun purchases(owner: String): PurchaseTotals
    suspend fun lots(owner: String, request: PageRequest<Int?>): HistoryPage<PointLot>
    suspend fun operations(owner: String, request: PageRequest<Unit>): HistoryPage<PointOperation>
}
