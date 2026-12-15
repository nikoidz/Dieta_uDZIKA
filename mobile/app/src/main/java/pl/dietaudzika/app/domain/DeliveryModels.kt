package pl.dietaudzika.app.domain

import java.time.OffsetDateTime

internal data class Ingredient(val name: String, val grams: Double)
internal data class MealPortion(
    val id: String, val name: String, val included: Boolean, val weight: Double, val kcal: Double,
    val protein: Double, val fat: Double, val carbs: Double, val allergens: List<String>, val ingredients: List<Ingredient>
)
internal data class DayDescription(val date: String, val diet: String, val kcal: Int)
internal data class DeliveryDay(
    val id: String, val date: String, val diet: String, val dietId: String, val kcal: Int, val status: String,
    val paid: Long, val version: Int, val canModify: Boolean, val canCancel: Boolean
)
internal data class DeliveryEvent(
    val at: String, val kind: String, val before: DayDescription, val after: DayDescription,
    val refund: Long, val surcharge: Long, val changedMeals: List<String>,
    val beforeAddress: PostalAddress?, val afterAddress: PostalAddress?
)
internal data class PendingChange(
    val id: String, val kind: String, val points: Long, val payable: Long, val expires: String, val paymentId: String?
)
internal data class DeliveryDetail(
    val day: DeliveryDay, val address: PostalAddress, val actualKcal: Double, val meals: List<MealPortion>,
    val history: List<DeliveryEvent>, val pendingId: String?, val pending: PendingChange?
)

internal data class DayEdit(
    val kind: String, val version: Int, val variant: String? = null, val kcal: Int? = null,
    val meal: String? = null, val address: String? = null, val date: String? = null
) : java.io.Serializable
internal sealed interface ChangeRequest {
    data class Single(val edit: DayEdit, val units: Long) : ChangeRequest
    data class Group(val edits: List<Pair<String, DayEdit>>, val units: Long) : ChangeRequest
    data class Cancel(val days: List<SelectableDay>) : ChangeRequest
}
internal data class PreviewMeal(val name: String, val included: Boolean)
internal data class ProposedDelivery(
    val kind: String, val original: String, val day: DayDescription, val address: PostalAddress,
    val meals: List<PreviewMeal>, val actualKcal: Double, val refund: Long, val surcharge: Long
)
internal data class ChangeQuote(
    val id: String, val expires: OffsetDateTime, val refund: Long, val surcharge: Long, val reserved: Long,
    val payable: Long, val proposals: List<ProposedDelivery>, val versions: List<String>,
    val oldValue: Long, val newValue: Long
)
internal data class ChangeLine(val dayId: String, val date: String, val refund: Long, val surcharge: Long)
internal data class ChangeReceipt(val id: String, val state: String, val lines: List<ChangeLine>)
internal data class GroupStatus(val state: String, val payable: Long, val expires: String, val paymentId: String?)
internal data class PurchaseQuote(
    val id: String, val expiry: OffsetDateTime, val daily: Long, val count: Int, val pointLimit: Long,
    val used: Long, val base: Long, val quantityPercent: Int, val renewalPercent: Int, val appliedPercent: Int,
    val discount: Long, val net: Long, val payable: Long, val savings: Long, val appliedDiscount: String
)
