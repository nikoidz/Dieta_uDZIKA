package pl.dietaudzika.app.data

import android.net.Uri
import javax.inject.Inject
import org.json.JSONObject
import pl.dietaudzika.app.core.AccountError
import pl.dietaudzika.app.core.checkoutMessage
import pl.dietaudzika.app.domain.*

internal class RemoteSettlementRepository @Inject constructor(private val session: AccountSession) : SettlementRepository {
    override suspend fun days(owner: String, selection: DaySelection): List<SelectableDay> {
        val orderId = selection.orderId
        val eligibility = if (selection.cancel) "can_cancel" else "can_modify"
        val seen = mutableSetOf<String>()
        val days = linkedMapOf<String, SelectableDay>()
        var cursor: String? = null
        do {
            val query = "?limit=100" + (cursor?.let { "&cursor=" + Uri.encode(it) } ?: "")
            val page = session.readForSession(owner, "orders/$orderId/days$query")
            val items = page.getJSONArray("items")
            for (i in 0 until items.length()) {
                val row = items.getJSONObject(i)
                val day = SelectableDay(row.getString("id"), row.getString("date"), row.getInt("version"), row.getBoolean(eligibility))
                days[day.id] = day
            }
            cursor = if (page.isNull("next_cursor")) null else page.getString("next_cursor")
            if (cursor != null && !seen.add(cursor)) throw java.io.IOException("Powtórzony kursor dostaw.")
        } while (cursor != null)
        return days.values.filter { selection.cancel || it.eligible }.sortedBy { it.date }
    }

    override suspend fun detail(owner: String, path: String) = session.readForSession(owner, path).deliveryDetail()

    override suspend fun groupReceipt(owner: String, path: String) = with(session.readForSession(owner, path)) {
        GroupStatus(getString("state"), getLong("payable_grosz"), getString("expires_at"), optionalText("payment_id"))
    }

    override suspend fun preview(owner: String, path: String, body: ChangeRequest) =
        session.postForSession(owner, path, body.payload()).changeQuote(body)

    override suspend fun confirm(owner: String, ticket: Confirmation): ConfirmationResult {
        return try {
            require(ticket.path == "orders" || ticket.path.matches(
                Regex("orders/[a-zA-Z0-9_-]+/(cancel-days|modify-days|days/[a-zA-Z0-9_-]+/(cancel|modify))")
            ))
            val body = JSONObject().put("quote_id", ticket.quote)
            val response = session.postForSession(owner, ticket.path, body, ticket.quote)
            val receipt = when {
                ticket.path == "orders" -> ChangeReceipt(response.getString("id"), response.getString("status"), emptyList())
                ticket.path.endsWith("/cancel-days") -> ChangeReceipt(ticket.quote, "APPLIED", response.rows("changes") {
                    ChangeLine(it.getString("day_id"), it.optionalText("date").orEmpty(), it.getLong("refund_units"), 0)
                })
                else -> ChangeReceipt(response.getString("id"), response.getString("state"),
                    if (ticket.path.endsWith("/modify-days")) response.rows("days") {
                        ChangeLine(it.getString("day_id"), it.getString("date"), it.getLong("refund_units"), it.getLong("surcharge_grosz"))
                    } else emptyList())
            }
            ConfirmationResult.Accepted(receipt)
        } catch (e: AccountError) {
            val rejected = if (ticket.path == "orders") {
                e.status == 404 || e.code in setOf("QUOTE_CHANGED", "QUOTE_EXPIRED", "POINTS_UNAVAILABLE", "QUOTE_ALREADY_USED")
            } else e.status in setOf(404, 409, 422)
            if (!rejected) throw e
            ConfirmationResult.Rejected(if (ticket.path == "orders") checkoutMessage(e)
                else e.detail?.takeIf { it.isNotBlank() } ?: checkoutMessage(e))
        }
    }

    override suspend fun order(owner: String, id: String): OrderReceiptData {
        val data = session.readForSession(owner, "orders/${Uri.encode(id)}")
        val price = data.getJSONObject("price")
        return OrderReceiptData(data.getString("number"), data.getInt("day_count"), data.getString("status"),
            price.getLong("points_used_units"), price.getLong("payable_grosz"),
            if (data.isNull("payment_id")) null else data.getString("payment_id"))
    }

    private fun JSONObject.payment() = PaymentAttempt(getString("id"), getString("status"),
        if (isNull("redirect_url")) null else getString("redirect_url"))

    override suspend fun start(owner: String, target: PaymentTarget, key: String): PaymentAttempt {
        val field = if (target.modification) "modification_id" else "order_id"
        return session.postForSession(owner, "payments/create", JSONObject().put(field, target.id), key).payment()
    }
    override suspend fun status(owner: String, id: String) =
        session.readForSession(owner, "payments/${Uri.encode(id)}/status").payment()
    override suspend fun cancel(owner: String, id: String) =
        session.postForSession(owner, "payments/${Uri.encode(id)}/cancel").payment()
}
