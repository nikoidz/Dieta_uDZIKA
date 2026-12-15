package pl.dietaudzika.app.data

import android.net.Uri
import javax.inject.Inject
import org.json.JSONObject
import pl.dietaudzika.app.domain.*

internal class RemoteHistoryRepository @Inject constructor(private val session: AccountSession) : HistoryRepository {
    private fun JSONObject.optional(name: String) = if (isNull(name)) null else getString(name)
    private fun JSONObject.source() = PointSource(optional("order_number"), optional("change_kind"))

    private suspend fun <T> page(owner: String, path: String, cursor: String?, parse: (JSONObject) -> T): HistoryPage<T> {
        val query = (if ('?' in path) "&limit=12" else "?limit=12") + (cursor?.let { "&cursor=" + Uri.encode(it) } ?: "")
        val data = session.readForSession(owner, path + query)
        val rows = data.getJSONArray("items")
        return HistoryPage(List(rows.length()) { parse(rows.getJSONObject(it)) },
            data.optional("next_cursor")?.takeIf { it.isNotBlank() && it != cursor })
    }

    private fun row(data: JSONObject) = with(data) {
        OrderRow(getString("id"), getString("number"), getString("diet_name"),
            getInt("initial_kcal"), getString("created_at"), getString("status"))
    }

    override suspend fun orders(owner: String, request: PageRequest<Unit>) =
        page(owner, "orders", request.cursor, ::row)

    override suspend fun days(owner: String, request: PageRequest<String>) =
        page(owner, "orders/${Uri.encode(request.filter)}/days", request.cursor) {
            DayRow(it.getString("id"), it.getString("date"), it.getString("status"))
        }

    override suspend fun order(owner: String, id: String): OrderDetails {
        val order = session.readForSession(owner, "orders/${Uri.encode(id)}")
        val summary = order.getJSONObject("history_summary")
        val price = order.getJSONObject("price")
        val offer = order.optJSONObject("renewal_offer")?.takeUnless { it.optBoolean("reserved") }?.let {
            RenewalOffer(it.getString("id"), it.getString("expires_at"), it.getInt("percent"))
        }
        return OrderDetails(row(order), order.getInt("day_count"), summary.getInt("completed_days"),
            summary.getInt("cancelled_days"), price.getLong("base_grosz"), price.getInt("applied_percent"),
            price.getLong("discount_grosz"), !order.isNull("paid_at"), price.getLong("points_used_units"),
            summary.getLong("p24_paid_grosz"), summary.getLong("credited_point_units"), summary.optional("payment_status"),
            price.getLong("payable_grosz"), summary.optString("payment_provider") == "DEMO",
            order.getBoolean("available_in_catalog"), offer, order.getString("diet_id"), order.getString("initial_variant_id"))
    }

    override suspend fun purchases(owner: String): PurchaseTotals {
        val data = session.readForSession(owner, "users/me/statistics")
        return PurchaseTotals(data.getLong("paid_orders"), data.getLong("repeat_orders"), data.getLong("scheduled_days"),
            data.getLong("completed_days"), data.getLong("spent_grosz"))
    }

    override suspend fun lots(owner: String, request: PageRequest<Int?>): HistoryPage<PointLot> {
        val path = request.filter?.let { "loyalty/expiring?within_days=$it" } ?: "loyalty/lots"
        return page(owner, path, request.cursor) {
            PointLot(it.getString("expires_on"), it.getString("granted_at"), it.getLong("initial_units"),
                it.getLong("balance_units"), it.getLong("reserved_units"), it.source())
        }
    }

    override suspend fun operations(owner: String, request: PageRequest<Unit>) =
        page(owner, "loyalty/transactions", request.cursor) {
            PointOperation(it.getString("type"), it.getLong("delta_units"), it.getString("occurred_at"),
                it.getString("expires_on"), it.source())
        }
}
