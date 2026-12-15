package pl.dietaudzika.app.domain

import android.net.Uri
import java.math.BigDecimal

internal data class AdminClient(val id: String, val name: String, val email: String, val created: String, val status: String, val paid: Long)
internal data class CustomerReport(
    val user: AdminClient, val repeats: Long, val linkRenewals: Long, val discounted: Long, val unknown: Long,
    val ordered: Long, val scheduled: Long, val completed: Long, val cancelled: Long, val favorite: String?,
    val spent: Long, val demo: Long, val available: Long
)
internal data class ManagedOrder(val order: OrderRow, val name: String, val email: String?)
internal data class AdminOrderReport(
    val customer: ManagedOrder, val count: Int, val net: Long, val points: Long, val payable: Long,
    val paid: String?, val payments: List<AdminPayment>, val days: List<DeliveryDetail>, val next: String?
)
internal data class DispatchRow(
    val id: String, val status: String, val customer: String, val diet: String, val kcal: Int, val address: PostalAddress,
    val orderId: String, val number: String
)
internal data class AdminPayment(
    val id: String, val amount: Long, val currency: String, val status: String, val modification: Boolean,
    val created: String, val provider: String, val number: String, val orderId: String
)
internal data class ProductionRow(val meal: String, val date: String, val diet: String, val kcal: Int, val portions: Long, val grams: BigDecimal)
internal data class KitchenDiet(val id: String, val name: String, val deliveries: Long, val meals: Long)
internal data class IngredientRow(
    val category: String, val name: String, val quantity: BigDecimal, val unit: String, val grams: BigDecimal, val piece: BigDecimal?
)
internal data class KitchenReport(
    val deliveries: Long, val meals: Long, val diets: List<KitchenDiet>, val categories: List<String>,
    val items: List<IngredientRow>, val next: String?
)

internal data class ReviewedPayment(val id: String, val amount: Long, val currency: String)

internal interface AdminRepository {
    suspend fun confirmReturn(owner: String, payment: ReviewedPayment)
    suspend fun customers(owner: String, request: PageRequest<String>): HistoryPage<AdminClient>
    suspend fun orders(owner: String, request: PageRequest<String>): HistoryPage<ManagedOrder>
    suspend fun payments(owner: String, request: PageRequest<String>): HistoryPage<AdminPayment>
    suspend fun dispatch(owner: String, request: PageRequest<String>): HistoryPage<DispatchRow>
    suspend fun production(owner: String, request: PageRequest<String>): HistoryPage<ProductionRow>
    suspend fun customer(owner: String, path: String): CustomerReport
    suspend fun order(owner: String, path: String): AdminOrderReport
    suspend fun delivery(owner: String, path: String): DeliveryDetail
    suspend fun kitchen(owner: String, path: String): KitchenReport
    suspend fun export(owner: String, query: String, destination: Uri)
}
