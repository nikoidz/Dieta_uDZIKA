package pl.dietaudzika.app.data

import android.net.Uri
import java.time.LocalDate
import javax.inject.Inject
import org.json.JSONArray
import org.json.JSONObject
import pl.dietaudzika.app.domain.*

internal class RemoteCheckoutRepository @Inject constructor(private val session: AccountSession) : CheckoutRepository {
    override suspend fun estimate(owner: String, request: EstimateRequest): DietEstimate {
        val input = JSONObject().put("variant_id", request.variant).put("day_count", request.days)
        request.promotion?.let { input.put("promotion_id", it) }
        val result = session.postForSession(owner, "orders/estimate", input)
        val price = result.getJSONObject("price")
        val next = result.optJSONObject("next_better_discount")?.let {
            NextDiscount(it.getInt("additional_days"), it.getInt("percent"))
        }
        return DietEstimate(request.days, price.getInt("applied_percent"), price.getLong("payable_grosz"), next)
    }

    override suspend fun validateOffer(owner: String, code: String): ValidatedOffer {
        val offer = session.postForSession(owner, "promotions/validate", JSONObject().put("token", code.trim()))
        return ValidatedOffer(offer.getString("id"), offer.getInt("percent"), offer.getString("expires_at"),
            offer.optBoolean("reserved"), offer.optionalText("link_receipt"),
            offer.optionalText("earliest_delivery_date")?.let(LocalDate::parse),
            offer.optionalText("source_last_delivery")?.let(LocalDate::parse), offer.optBoolean("delivery_gap"))
    }

    override suspend fun addresses(owner: String): List<SavedAddress> {
        val result = mutableListOf<SavedAddress>()
        val seen = mutableSetOf<String>()
        var cursor: String? = null
        do {
            val page = session.readForSession(owner, "addresses?limit=100" + (cursor?.let { "&cursor=" + Uri.encode(it) } ?: ""))
            val items = page.getJSONArray("items")
            for (i in 0 until items.length()) {
                val row = items.getJSONObject(i)
                val a = row.getJSONObject("address")
                result += SavedAddress(row.getString("id"), a.postalAddress(),
                    row.getBoolean("is_default"), region(row.getJSONObject("region")))
            }
            cursor = if (page.isNull("next_cursor")) null else page.getString("next_cursor")
            if (cursor != null && !seen.add(cursor)) throw java.io.IOException("Powtórzony kursor adresów.")
        } while (cursor != null)
        return result.sortedByDescending { it.default }
    }

    override suspend fun availability(owner: String, query: CalendarQuery): Map<LocalDate, DayOption> {
        val (month, skip) = query
        val path = "calendar/availability?from=${month.atDay(1)}&to=${month.atEndOfMonth()}&skip_weekends=$skip&limit=31"
        val rows = session.readForSession(owner, path).getJSONArray("items")
        return (0 until rows.length()).associate { i ->
            val item = rows.getJSONObject(i)
            val allowed = item.getBoolean("selectable")
            LocalDate.parse(item.getString("date")) to DayOption(allowed,
                if (allowed) null else item.optString("reason", "Termin niedostępny."))
        }
    }

    override suspend fun generate(owner: String, range: DateRange): List<String> {
        val body = JSONObject().put("start", range.start).put("day_count", range.count).put("skip_weekends", range.skip)
        range.end?.let { body.put("end", it) }
        val dates = session.postForSession(owner, "calendar/generate-dates", body).getJSONArray("dates")
        val result = List(dates.length()) { LocalDate.parse(dates.getString(it)).toString() }
        check(result.isNotEmpty() && result.size == range.count && result.distinct().size == range.count)
        return result
    }

    override suspend fun price(owner: String, selection: OrderSelection, units: Long): PriceResult {
        val dates = JSONArray(selection.dates)
        val check = JSONObject().put("dates", dates).put("skip_weekends", selection.skip).put("day_count", dates.length())
        val valid = session.postForSession(owner, "calendar/validate-dates", check)
        if (!valid.getBoolean("valid")) return PriceResult.Invalid(valid.getString("reason"))
        val body = JSONObject().put("variant_id", selection.variant).put("address_id", selection.address)
            .put("dates", dates).put("skip_weekends", selection.skip).put("requested_point_units", units)
        selection.promotion?.let { body.put("promotion_id", it) }
        selection.linkReceipt?.let { body.put("link_receipt", it) }
        val quote = session.postForSession(owner, "orders/quote", body)
        return PriceResult.Quoted(quote.purchaseQuote())
    }
}
