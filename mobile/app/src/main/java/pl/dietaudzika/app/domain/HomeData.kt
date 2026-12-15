package pl.dietaudzika.app.domain

import java.time.LocalDate

internal data class HomeOrder(val id: String, val number: String)
internal data class HomeDay(val id: String, val order: String, val date: LocalDate, val diet: String, val dietId: String, val kcal: Int)
internal data class HomeOffer(val id: String, val order: String, val percent: Int, val until: LocalDate, val reserved: Boolean)
internal data class CustomerHome(val orders: List<HomeOrder>, val days: List<HomeDay>, val balance: Long, val offers: List<HomeOffer>,
    val tiers: List<DiscountTier>)
internal data class DietSales(val name: String, val orders: Long)
internal data class SalesSummary(
    val paid: Long, val repeats: Long, val returning: Long, val sandbox: Long, val demo: Long,
    val surcharges: Long, val points: Long, val diets: List<DietSales>,
    val linkRenewals: Long?, val discountedRenewals: Long?, val verifiedPayments: Long
)
internal data class AdminHome(
    val date: LocalDate, val registered: Long, val verified: Long, val customers: Long, val activeCustomers: Long, val activeOrders: Long,
    val today: Long, val tomorrow: Long, val future: Long, val cancelled: Long, val sales: SalesSummary
)
internal data class DiscountTier(val from: Int, val through: Int?, val percent: Int)
internal data class NextDiscount(val additionalDays: Int, val percent: Int)
internal data class DietEstimate(val days: Int, val discount: Int, val payable: Long, val next: NextDiscount?)

