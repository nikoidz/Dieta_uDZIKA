package pl.dietaudzika.app.demo

import android.content.Context
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.Saver
import java.time.LocalDate
import org.json.JSONObject

class Draft {
    var dietId by mutableStateOf("forest")
    var kcal by mutableIntStateOf(2000)
    var days by mutableIntStateOf(7)
    var skipWeekends by mutableStateOf(false)
    var dates by mutableStateOf(emptyList<LocalDate>())
    var label by mutableStateOf("Dom")
    var city by mutableStateOf("")
    var postal by mutableStateOf("")
    var street by mutableStateOf("")
    var house by mutableStateOf("")
    var flat by mutableStateOf("")
    var notes by mutableStateOf("")

    val diet get() = DemoCatalog.diets.first { it.id == dietId }
    val quote get() = DemoCatalog.quote(diet, kcal, days)
    val addressValid get() = city.isNotBlank() && postal.matches(Regex("[0-9]{2}-[0-9]{3}")) && house.isNotBlank() && label.isNotBlank()
    val address get() = listOf(street.trim(), house.trim() + if (flat.isBlank()) "" else "/" + flat.trim()).filter(String::isNotBlank).joinToString(" ") + ", " + postal + " " + city.trim()
    fun changeDays(value: Int) {
        days = value
        dates = dates.sorted().take(value)
    }
    fun toJson() = JSONObject().apply {
        put("diet", dietId); put("kcal", kcal); put("days", days); put("weekends", skipWeekends)
        put("dates", dates.joinToString(",")); put("label", label); put("city", city)
        put("postal", postal); put("street", street); put("house", house); put("flat", flat); put("notes", notes)
    }.toString()

    companion object {
        fun read(raw: String?): Draft = runCatching {
            val data = JSONObject(requireNotNull(raw))
            Draft().apply {
                dietId = data.getString("diet").also { id -> require(DemoCatalog.diets.any { it.id == id }) }
                kcal = data.getInt("kcal").also { require(it in DemoCatalog.calories) }
                days = data.getInt("days").also { require(it in 1..365) }
                skipWeekends = data.getBoolean("weekends")
                dates = data.getString("dates").split(",").filter(String::isNotEmpty).map(LocalDate::parse).distinct().sorted().take(days)
                label = data.getString("label"); city = data.getString("city"); postal = data.getString("postal")
                street = data.getString("street"); house = data.getString("house"); flat = data.getString("flat"); notes = data.getString("notes")
            }
        }.getOrElse { Draft() }

        val saver = Saver<Draft, String>(save = { it.toJson() }, restore = { read(it) })
    }
}

class DraftStore(context: Context) {
    private val settings = context.getSharedPreferences("studio_diety", Context.MODE_PRIVATE)
    var saved: String?
        get() = settings.getString("draft", null)
        set(value) { settings.edit().putString("draft", value).apply() }
}
