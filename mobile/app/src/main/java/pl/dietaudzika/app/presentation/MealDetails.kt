package pl.dietaudzika.app.presentation

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import java.text.NumberFormat
import pl.dietaudzika.app.core.polish
import pl.dietaudzika.app.domain.MealPortion

@Composable
private fun mealNumbers() = remember { NumberFormat.getNumberInstance(polish).apply { maximumFractionDigits = 2 } }

@Composable
internal fun energyLabel(kcal: Double) = mealNumbers().format(kcal) + " kcal"

@Composable
internal fun MealDetails(meal: MealPortion) {
    var expanded by rememberSaveable(meal.id) { mutableStateOf(false) }
    val number = mealNumbers()
    fun grams(value: Double) = number.format(value) + " g"
    Card(onClick = { expanded = !expanded }, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(meal.name + if (meal.included) "" else " · usunięty",
                style = MaterialTheme.typography.titleMedium)
            Text(grams(meal.weight) + " · " + number.format(meal.kcal) + " kcal")
            Text(if (expanded) "Zwiń szczegóły" else "Skład, alergeny i wartości odżywcze",
                color = MaterialTheme.colorScheme.primary)
            if (expanded) {
                Eyebrow("Alergeny")
                Text(meal.allergens.joinToString(", ").ifBlank { "Brak oznaczonych alergenów." })
                InfoRow("Białko", grams(meal.protein))
                InfoRow("Tłuszcze", grams(meal.fat))
                InfoRow("Węglowodany", grams(meal.carbs))
                Eyebrow("Skład porcji")
                meal.ingredients.forEach { InfoRow(it.name, grams(it.grams)) }
            }
        }
    }
}
