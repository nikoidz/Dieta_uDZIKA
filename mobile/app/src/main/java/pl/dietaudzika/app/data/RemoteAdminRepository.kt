package pl.dietaudzika.app.data

import android.content.Context
import android.net.Uri
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.IOException
import javax.inject.Inject
import kotlinx.coroutines.*
import org.json.JSONObject
import pl.dietaudzika.app.domain.*

internal class RemoteAdminRepository @Inject constructor(
    private val session: AccountSession, @param:ApplicationContext private val context: Context
) : AdminRepository {
    private suspend fun <T> page(owner: String, request: PageRequest<String>, parse: (JSONObject) -> T): HistoryPage<T> {
        val path = request.filter
        val query = (if ('?' in path) "&limit=12" else "?limit=12") +
            (request.cursor?.let { "&cursor=" + Uri.encode(it) } ?: "")
        val data = report(owner, path + query)
        val rows = data.getJSONArray("items")
        val next = if (data.isNull("next_cursor")) null else data.getString("next_cursor").takeIf { it.isNotBlank() }
        return HistoryPage(List(rows.length()) { parse(rows.getJSONObject(it)) }, next)
    }

    private suspend fun report(owner: String, path: String): JSONObject {
        require(path.startsWith("admin/"))
        return session.readForSession(owner, path)
    }

    private fun client(row: JSONObject) = with(row.getJSONObject("user")) {
        AdminClient(getString("id"), getString("first_name") + " " + getString("last_name"), getString("email"),
            getString("created_at"), getString("status"), row.getJSONObject("statistics").getLong("paid_orders"))
    }

    private fun orderRow(item: JSONObject) = with(item.getJSONObject("order")) {
        ManagedOrder(OrderRow(getString("id"), getString("number"), getString("diet_name"), getInt("initial_kcal"),
            getString("created_at"), getString("status")), item.getString("customer_name"), item.optionalText("customer_email"))
    }

    private fun payment(row: JSONObject) = with(row.getJSONObject("payment")) {
        AdminPayment(getString("id"), getLong("amount_grosz"), getString("currency"), getString("status"),
            !row.isNull("modification_id"), row.getString("created_at"), row.getString("provider"),
            row.getString("order_number"), row.getString("related_order_id"))
    }

    override suspend fun customers(owner: String, request: PageRequest<String>) = page(owner, request, ::client)
    override suspend fun payments(owner: String, request: PageRequest<String>) = page(owner, request, ::payment)
    override suspend fun orders(owner: String, request: PageRequest<String>) = page(owner, request, ::orderRow)
    override suspend fun production(owner: String, request: PageRequest<String>) = page(owner, request) {
        ProductionRow(it.getString("meal_name"), it.getString("date"), it.getString("diet_name"),
            it.getInt("kcal"), it.getLong("portions"), it.getString("grams").toBigDecimal())
    }
    override suspend fun dispatch(owner: String, request: PageRequest<String>) = page(owner, request) {
        val day = it.getJSONObject("day")
        DispatchRow(day.getString("id"), day.getString("status"), it.getString("customer_name"), day.getString("diet_name"),
            day.getInt("kcal"), it.getJSONObject("address").postalAddress(), day.getString("order_id"), it.getString("order_number"))
    }

    override suspend fun delivery(owner: String, path: String) = report(owner, path).deliveryDetail()

    override suspend fun customer(owner: String, path: String): CustomerReport {
        val data = report(owner, path)
        return with(data.getJSONObject("statistics")) {
            CustomerReport(client(data), getLong("repeat_orders"), getLong("link_renewals"), getLong("discounted_renewals"),
                getLong("unknown_source_renewals"), getLong("ordered_days"), getLong("scheduled_days"), getLong("completed_days"),
                getLong("cancelled_days"), optionalText("favorite_diet"), getLong("spent_grosz"), getLong("demo_grosz"),
                data.getLong("available_point_units"))
        }
    }

    override suspend fun order(owner: String, path: String): AdminOrderReport {
        val data = report(owner, path)
        val customer = data.getJSONObject("order")
        val order = customer.getJSONObject("order")
        val price = order.getJSONObject("price")
        return AdminOrderReport(orderRow(customer), order.getInt("day_count"), price.getLong("net_grosz"), price.getLong("points_used_units"),
            price.getLong("payable_grosz"), order.optionalText("paid_at"), data.rows("payments", ::payment),
            data.rows("days") { it.deliveryDetail() }, data.optionalText("next_days_cursor"))
    }

    override suspend fun kitchen(owner: String, path: String): KitchenReport {
        val data = report(owner, path)
        val categories = data.getJSONArray("categories")
        return KitchenReport(data.getLong("deliveries"), data.getLong("meals"), data.rows("diets") {
            KitchenDiet(it.getString("diet_id"), it.getString("name"), it.getLong("deliveries"), it.getLong("meals"))
        }, List(categories.length()) { categories.getString(it) }, data.rows("items") {
            IngredientRow(it.getString("category"), it.getString("name"), it.getString("quantity").toBigDecimal(),
                it.getString("unit"), it.getString("grams").toBigDecimal(), it.optionalText("grams_per_piece")?.toBigDecimal())
        }, data.optionalText("next_cursor"))
    }

    override suspend fun confirmReturn(owner: String, payment: ReviewedPayment) {
        val path = "admin/payments/${Uri.encode(payment.id)}/confirm-return"
        val response = session.postForSession(owner, path)
        check(response.getString("id") == payment.id && response.getString("status") == "CANCELLED" &&
            response.getLong("amount_grosz") == payment.amount && response.getString("currency") == payment.currency)
    }

    override suspend fun export(owner: String, query: String, destination: Uri) {
        require(destination.scheme == "content")
        val csv = session.requestForSession(owner, "admin/ingredient-demand/export?$query")
        withContext(Dispatchers.IO) {
            ensureActive()
            if (session.sessionId.value != owner) throw CancellationException()
            val stream = context.contentResolver.openOutputStream(destination, "wt") ?: throw IOException()
            stream.bufferedWriter(Charsets.UTF_8).use { it.write(csv) }
        }
    }
}
