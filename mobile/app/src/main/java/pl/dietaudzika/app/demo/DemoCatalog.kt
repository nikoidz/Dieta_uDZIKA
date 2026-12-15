package pl.dietaudzika.app.demo

import java.math.BigDecimal
import java.time.DayOfWeek
import java.time.LocalDate
import pl.dietaudzika.app.R

data class Diet(
    val id: String, val name: String, val category: String, val base: Int,
    val description: String, val meals: List<String>, val picture: Int,
)

data class Quote(val daily: Int, val days: Int, val percent: Int) {
    val subtotal get() = daily * days
    val saving get() = BigDecimal(subtotal * percent).movePointLeft(2)
    val total get() = BigDecimal(subtotal) - saving
}

// Wyłącznie lokalny tryb demonstracyjny.
object DemoCatalog {
    val calories = (1000..2500 step 250).toList()
    val diets = listOf(
        Diet("forest", "Leśna Uczta", "Kuchnia leśna", 69, "Dziczyzna, pachnące grzyby i owoce lasu. Pięć dań inspirowanych polską kuchnią sezonową.",
            listOf("Jajecznica z rydzami", "Skyr z jeżynami i orzechami", "Gulasz z dzika z kaszą gryczaną", "Naleśniki z jagodami", "Sałatka z pieczonym jeleniem"), R.drawable.food_forest),
        Diet("classic", "Dzika Klasyka", "Zbilansowana", 49, "Znane smaki w nowym wydaniu. Kasze, warzywa, ryby i chude mięso.",
            listOf("Owsianka z jagodami", "Kanapka z pastą jajeczną", "Pieczony indyk z kaszą", "Jogurt z malinami", "Sałatka z kurczakiem"), R.drawable.food_classic),
        Diet("strong", "Silny Dzik", "Wysokobiałkowa", 59, "Jaja, skyr i chude mięso w sycących posiłkach.",
            listOf("Omlet z twarogiem", "Skyr z jagodami", "Indyk z ryżem", "Naleśniki z serkiem", "Sałatka z jajkiem"), R.drawable.food_strong),
        Diet("veggie", "Zielony Dzik", "Wegetariańska", 49, "Warzywa, nabiał i jajka. W menu znajdziesz leśne grzyby i sezonowe dodatki.",
            listOf("Jajecznica z grzybami", "Koktajl jogurtowy", "Risotto z borowikami", "Naleśniki z twarogiem", "Sałatka z halloumi"), R.drawable.food_veggie),
        Diet("fish", "Morski Dzik", "Rybna", 59, "Ryby, owoce morza i warzywa z pełnoziarnistymi dodatkami.",
            listOf("Jajka z awokado", "Pasta z tuńczyka", "Łosoś z brokułami", "Jogurt z owocami", "Sałatka z krewetkami"), R.drawable.food_fish),
        Diet("vegan", "Roślinny Dzik", "Wegańska", 52, "Strączki, tofu i zboża w całkowicie roślinnym menu.",
            listOf("Tofucznica z grzybami", "Owsianka owsiana z gruszką", "Curry z ciecierzycy", "Chia z jagodami", "Sałatka z tofu"), R.drawable.food_vegan),
        Diet("med", "Dieta Śródziemnomorska", "Śródziemnomorska", 55, "Oliwa, ryby, pomidory i świeże zioła w kuchni południa.",
            listOf("Jogurt grecki z owocami", "Grzanka z pomidorami", "Dorsz z oliwkami", "Orzechy i winogrona", "Sałatka grecka"), R.drawable.food_med),
        Diet("keto", "Keto Dzik", "Ketogeniczna", 62, "Kompozycje z jajek, ryb, mięsa i warzyw o niskiej zawartości węglowodanów.",
            listOf("Jajka z awokado", "Roladki z łososia", "Wołowina z kalafiorem", "Deser kokosowy", "Sałatka z oliwkami"), R.drawable.food_keto)
    )

    fun quote(diet: Diet, kcal: Int, days: Int): Quote {
        require(kcal in calories && days in 1..365)
        val percent = when (days) { in 1..10 -> 0; in 11..20 -> 5; in 21..30 -> 10; else -> 15 }
        return Quote(diet.base + (kcal - 1000) / 250 * 4, days, percent)
    }

    fun available(date: LocalDate, today: LocalDate, skipWeekends: Boolean): Boolean =
        !date.isBefore(today.plusDays(4)) &&
            !(skipWeekends && date.dayOfWeek in setOf(DayOfWeek.SATURDAY, DayOfWeek.SUNDAY))

    fun dates(from: LocalDate, today: LocalDate, count: Int, skipWeekends: Boolean): List<LocalDate> =
        generateSequence(maxOf(from, today.plusDays(4))) { it.plusDays(1) }
            .filter { available(it, today, skipWeekends) }.take(count).toList()
}
