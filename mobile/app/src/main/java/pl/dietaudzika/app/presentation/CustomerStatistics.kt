package pl.dietaudzika.app.presentation

import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import pl.dietaudzika.app.core.formattedPrice

@Composable
internal fun CustomerStatistics(model: HistoryViewModel) {
    SectionTitle("Podsumowanie zakupów")
    var revision by androidx.compose.runtime.saveable.rememberSaveable { mutableIntStateOf(0) }
    AccountSection(model.purchases, Unit, revision) { totals ->
        if (totals.paid == 0L) Text("Nie masz jeszcze opłaconych zamówień.")
        InfoRow("Opłacone zamówienia", totals.paid.toString())
        InfoRow("Ponowne zamówienia", totals.repeats.toString())
        InfoRow("Zaplanowane dostawy", totals.scheduled.toString())
        InfoRow("Zrealizowane dostawy", totals.completed.toString())
        InfoRow("Zweryfikowane wpłaty i dopłaty P24 Sandbox", formattedPrice(totals.sandboxGrosz))
        TextButton(onClick = { revision++ }) { Text("Odśwież statystyki") }
    }
}
