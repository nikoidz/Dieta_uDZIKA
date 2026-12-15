package pl.dietaudzika.app.domain

import java.time.LocalDate
import java.time.YearMonth

internal data class EstimateRequest(val variant: String, val days: Int, val promotion: String?)
internal data class ValidatedOffer(val id: String, val percent: Int, val expires: String, val reserved: Boolean, val receipt: String?,
    val earliestDelivery: LocalDate?, val sourceLastDelivery: LocalDate?, val deliveryGap: Boolean)

internal data class DayOption(val enabled: Boolean, val reason: String?)
internal data class CalendarQuery(val month: YearMonth, val skip: Boolean)
internal data class DateRange(val start: String, val end: String?, val count: Int, val skip: Boolean)
internal data class OrderSelection(
    val variant: String, val address: String, val dates: List<String>, val skip: Boolean,
    val promotion: String?, val linkReceipt: String?
)
internal sealed interface PriceResult {
    data class Invalid(val reason: String) : PriceResult
    data class Quoted(val quote: PurchaseQuote) : PriceResult
}
internal interface CheckoutRepository {
    suspend fun estimate(owner: String, request: EstimateRequest): DietEstimate
    suspend fun validateOffer(owner: String, code: String): ValidatedOffer
    suspend fun addresses(owner: String): List<SavedAddress>
    suspend fun availability(owner: String, query: CalendarQuery): Map<LocalDate, DayOption>
    suspend fun generate(owner: String, range: DateRange): List<String>
    suspend fun price(owner: String, selection: OrderSelection, units: Long): PriceResult
}
