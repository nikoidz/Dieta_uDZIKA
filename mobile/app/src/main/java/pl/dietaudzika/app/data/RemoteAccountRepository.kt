package pl.dietaudzika.app.data

import android.net.Uri
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import javax.inject.Inject
import org.json.JSONArray
import org.json.JSONObject
import pl.dietaudzika.app.domain.*

internal class RemoteAccountRepository @Inject constructor(private val session: AccountSession) : AccountRepository {
    override val sessionId = session.sessionId
    override val sessionExpired = session.sessionExpired
    override suspend fun profile(owner: String) = session.profile(owner)
    override suspend fun resend(email: String) =
        session.postAccountRequest("resend-verification", JSONObject().put("email", email))
    override suspend fun login(email: String, password: String) = session.login(email, password)
    override suspend fun logout() = session.logout()

    override suspend fun pending(owner: String, cursor: String?): PendingPage {
        val query = "orders?pending_only=true&limit=10" + (cursor?.let { "&cursor=" + Uri.encode(it) } ?: "")
        val page = session.readForSession(owner, query)
        return PendingPage(page.getJSONArray("items").objects {
            PendingOrder(it.getString("id"), it.getString("number"), it.getJSONObject("price").getLong("payable_grosz"))
        }, page.optString("next_cursor").takeUnless { page.isNull("next_cursor") || it.isBlank() })
    }

    override suspend fun wallet(owner: String): WalletSummary {
        val data = session.readForSession(owner, "loyalty/wallet")
        return WalletSummary(data.getLong("available_units"), data.getLong("reserved_units"),
            data.getLong("expiring_30d_units"), data.optString("next_expiry").takeUnless { data.isNull("next_expiry") },
            data.getLong("available_value_grosz"))
    }

    private fun <T> JSONArray.objects(parse: (JSONObject) -> T): List<T> =
        List(length()) { index -> parse(getJSONObject(index)) }

    override suspend fun customer(owner: String): CustomerHome {
        val data = session.readForSession(owner, "users/me/dashboard")
        return CustomerHome(
            data.getJSONArray("active_orders").objects { HomeOrder(it.getString("id"), it.getString("number")) },
            data.getJSONArray("next_deliveries").objects {
                HomeDay(it.getString("id"), it.getString("order_id"), LocalDate.parse(it.getString("date")),
                    it.getString("diet_name"), it.getString("diet_id"), it.getInt("kcal"))
            },
            data.getJSONObject("wallet").getLong("available_units"),
            data.getJSONArray("promotions").objects {
                HomeOffer(it.getString("id"), it.getString("source_order_id"), it.getInt("percent"),
                    OffsetDateTime.parse(it.getString("expires_at")).atZoneSameInstant(ZoneId.of("Europe/Warsaw")).toLocalDate(),
                    it.optBoolean("reserved"))
            },
            data.getJSONArray("quantity_discount_tiers").objects {
                DiscountTier(it.getInt("from_days"), if (it.isNull("through_days")) null else it.getInt("through_days"),
                    it.getInt("percent"))
            }
        )
    }

    private fun JSONObject.salesSummary() = SalesSummary(
        getLong("paid_orders"), getLong("repeat_orders"), getLong("returning_customers"),
        getLong("sandbox_grosz"), getLong("demo_grosz"), getLong("surcharge_grosz"), getLong("spent_point_units"),
        getJSONArray("popular_diets").objects { DietSales(it.getString("name"), it.getLong("orders")) },
        if (isNull("link_renewals")) null else getLong("link_renewals"),
        if (isNull("discounted_renewals")) null else getLong("discounted_renewals"), getLong("verified_payments_grosz")
    )

    override suspend fun admin(owner: String): AdminHome = with(session.readForSession(owner, "admin/dashboard")) {
        AdminHome(LocalDate.parse(getString("business_date")), getLong("registered_users"), getLong("verified_users"),
            getLong("customers"), getLong("active_customers"), getLong("active_orders"), getLong("deliveries_today"), getLong("deliveries_tomorrow"),
            getLong("future_deliveries"), getLong("cancelled_deliveries"), salesSummary())
    }

    override suspend fun sales(owner: String, period: Pair<String, String>): SalesSummary =
        session.readForSession(owner, "admin/statistics?from=${period.first}&to=${period.second}").salesSummary()

    override suspend fun menu(owner: String, day: HomeDay): List<String> {
        val data = session.readForSession(owner, "orders/${day.order}/days/${day.id}")
        return data.getJSONArray("meals").objects { portion ->
            if (portion.getBoolean("included")) portion.getJSONObject("meal").getString("name") else null
        }.filterNotNull()
    }
}
