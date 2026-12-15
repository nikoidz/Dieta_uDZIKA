package pl.dietaudzika.app.presentation

import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.core.warsawToday

@Composable
internal fun ProductionReport() {
    val model: AdminViewModel = hiltViewModel()
    val today = remember { warsawToday().toString() }
    var start by rememberSaveable { mutableStateOf(today) }
    var end by rememberSaveable { mutableStateOf(today) }
    var revision by rememberSaveable { mutableIntStateOf(0) }
    Heading("Raport produkcyjny")
    ReportPeriod(today, "Dzień dostawy") { first, last ->
        start = first; end = last; revision++
    }
    SectionTitle(if (start == end) dayDate(start) else dayDate(start) + " – " + dayDate(end))
    TextButton(onClick = { revision++ }) { Text("Odśwież raport") }
    key(revision) {
        HistoryEntries(model.production, "admin/production-summary?from=$start&to=$end",
            "Brak porcji do przygotowania w wybranym okresie.") { row ->
            SectionTitle(row.meal)
            Text(dayDate(row.date) + " · " + row.diet + " · " + row.kcal + " kcal")
            InfoRow("Liczba porcji", row.portions.toString())
            InfoRow("Łączna masa", kitchenQuantity(row.grams) + " g")
        }
    }
}
