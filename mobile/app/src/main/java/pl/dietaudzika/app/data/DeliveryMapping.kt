package pl.dietaudzika.app.data

import java.time.LocalDate
import java.time.OffsetDateTime
import org.json.JSONArray
import org.json.JSONObject
import pl.dietaudzika.app.domain.*

internal fun <T> JSONObject.rows(name: String, parse: (JSONObject) -> T): List<T> {
    val items = getJSONArray(name)
    return List(items.length()) { parse(items.getJSONObject(it)) }
}

internal fun JSONObject.optionalText(name: String) = if (isNull(name)) null else getString(name)

internal fun PostalAddress.body() = JSONObject().put("label", label.trim()).put("city", city.trim()).put("postal_code", postal)
    .put("building", building.trim()).apply {
        if (street.isNotBlank()) put("street", street.trim())
        if (apartment.isNotBlank()) put("apartment", apartment.trim())
        if (instructions.isNotBlank()) put("instructions", instructions.trim())
    }

internal fun region(data: JSONObject) = DeliveryRegion(data.getBoolean("deliverable"), data.getString("nearest_city"), data.getDouble("distance_km"))

internal fun JSONObject.postalAddress() = PostalAddress(optString("label"), getString("city"), getString("postal_code"),
    optString("street"), getString("building"), optString("apartment"), optString("instructions"))

private fun JSONObject.description() = DayDescription(LocalDate.parse(getString("date")).toString(), getString("diet_name"), getInt("kcal"))

private fun JSONObject.changedMealNames(kind: String): List<String> {
    val restored = when (kind) {
        "RESTORE_MEAL" -> true
        "REMOVE_MEAL" -> false
        else -> return emptyList()
    }
    if (isNull("previous_meals") || isNull("updated_meals")) return emptyList()
    val previous = rows("previous_meals") { it }.associateBy { it.getString("id") }
    return rows("updated_meals") { it }.mapNotNull { portion ->
        val old = previous[portion.getString("id")] ?: return@mapNotNull null
        if (old.getBoolean("included") != restored && portion.getBoolean("included") == restored) {
            portion.getJSONObject("meal").getString("name")
        } else null
    }
}

internal fun JSONObject.deliveryDetail(): DeliveryDetail {
    val source = getJSONObject("day")
    val day = with(source) {
        DeliveryDay(getString("id"), LocalDate.parse(getString("date")).toString(), getString("diet_name"), getString("diet_id"), getInt("kcal"),
            getString("status"), getLong("paid_value_grosz"), getInt("version"), getBoolean("can_modify"), getBoolean("can_cancel"))
    }
    val meals = rows("meals") { portion ->
        val meal = portion.getJSONObject("meal")
        val n = meal.getJSONObject("nutrition")
        val allergens = meal.getJSONArray("allergens")
        MealPortion(portion.getString("id"), meal.getString("name"), portion.getBoolean("included"), meal.getDouble("weight_g"),
            n.getDouble("kcal"), n.getDouble("protein_g"), n.getDouble("fat_g"), n.getDouble("carbs_g"),
            List(allergens.length()) { allergens.getString(it) }, meal.rows("ingredients") { Ingredient(it.getString("name"), it.getDouble("grams")) })
    }
    val history = rows("change_history") {
        val kind = it.getString("kind")
        DeliveryEvent(OffsetDateTime.parse(it.getString("at")).toString(), kind,
            it.getJSONObject("before").description(), it.getJSONObject("after").description(),
            it.getLong("refund_units"), it.getLong("surcharge_grosz"), it.changedMealNames(kind),
            it.optJSONObject("before_address")?.postalAddress(), it.optJSONObject("after_address")?.postalAddress())
    }
    val pending = optJSONObject("pending_change")?.let {
        PendingChange(getString("pending_change_id"), it.getString("kind"), it.getLong("requested_points_units"),
            it.getLong("payable_grosz"), OffsetDateTime.parse(it.getString("expires_at")).toString(), it.optionalText("payment_id"))
    }
    return DeliveryDetail(day, getJSONObject("address").postalAddress(), getJSONObject("actual").getDouble("kcal"),
        meals, history, optionalText("pending_change_id"), pending)
}

private fun DayEdit.payload() = JSONObject().put("kind", kind).put("version", version).apply {
    variant?.let { put("variant_id", it) }
    kcal?.let { put("kcal", it) }
    meal?.let { put("day_meal_id", it) }
    address?.let { put("address_id", it) }
    date?.let { put("delivery_date", it) }
}

internal fun ChangeRequest.payload(): JSONObject = when (this) {
    is ChangeRequest.Single -> edit.payload().put("requested_point_units", units)
    is ChangeRequest.Group -> JSONObject().put("requested_point_units", units).put("days", JSONArray(edits.map {
        JSONObject().put("day_id", it.first).put("change", it.second.payload())
    }))
    is ChangeRequest.Cancel -> JSONObject().put("days", JSONArray(days.map {
        JSONObject().put("day_id", it.id).put("version", it.version)
    }))
}

internal fun JSONObject.changeQuote(request: ChangeRequest): ChangeQuote {
    val single = request is ChangeRequest.Single
    val cancelGroup = request is ChangeRequest.Cancel
    fun proposal(row: JSONObject): ProposedDelivery {
        val content = if (single) row.getJSONObject("proposed_day") else row
        val day = content.getJSONObject("day").description()
        val meals = content.rows("meals") {
            val meal = if (single) it.getJSONObject("meal") else it
            PreviewMeal(meal.getString("name"), it.getBoolean("included"))
        }
        return ProposedDelivery(row.getString("kind"), if (single) day.date else row.getString("original_date"), day,
            content.getJSONObject("address").postalAddress(), meals, content.getJSONObject("actual").getDouble("kcal"),
            row.getLong("refund_units"), row.getLong("surcharge_grosz"))
    }
    val proposals = when (request) {
        is ChangeRequest.Single -> listOf(proposal(this))
        is ChangeRequest.Group -> rows("days", ::proposal)
        is ChangeRequest.Cancel -> emptyList()
    }
    val echoedDays = if (single) listOf(getJSONObject("day")) else rows("days") { it }
    val versions = echoedDays.map { it.getString("day_id") + "/" + it.getInt("version") }
    return ChangeQuote(getString("id"), OffsetDateTime.parse(getString("expires_at")), getLong("refund_units"),
        if (cancelGroup) 0 else getLong("surcharge_grosz"), if (cancelGroup) 0 else getLong("reserved_if_confirmed_units"),
        if (cancelGroup) 0 else getLong("payable_grosz"), proposals, versions,
        if (single) getLong("old_value_grosz") else 0, if (single) getLong("new_value_grosz") else 0)
}

internal fun JSONObject.purchaseQuote(): PurchaseQuote {
    val price = getJSONObject("price")
    return PurchaseQuote(getString("id"), OffsetDateTime.parse(getString("expires_at")), getLong("daily_grosz"),
        getInt("day_count"), optLong("max_point_units_by_price", -1), price.getLong("points_used_units"),
        price.getLong("base_grosz"), price.getInt("quantity_percent"), price.getInt("renewal_percent"),
        price.getInt("applied_percent"), price.getLong("discount_grosz"), price.getLong("net_grosz"), price.getLong("payable_grosz"),
        getLong("total_savings_grosz"), price.getString("applied_discount"))
}
