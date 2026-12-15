package pl.dietaudzika.app.presentation

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.core.warsawToday

@Composable
internal fun AdminDeliveries(openOrder: (String) -> Unit) {
    val model: AdminViewModel = hiltViewModel()
    var date by rememberSaveable { mutableStateOf(warsawToday().toString()) }
    var revision by rememberSaveable { mutableIntStateOf(0) }
    var expanded by rememberSaveable(date) { mutableStateOf<String?>(null) }

    Heading("Dostawy na dzień")
    ReportDateFilter("Dzień dostawy", date, clearable = false) { date = it }
    TextButton(onClick = { revision++; expanded = null }) { Text("Odśwież dostawy") }
    key(date, revision) {
        HistoryEntries(model.dispatch, "admin/deliveries?date=$date", "Brak dostaw na wybrany dzień.") { item ->
            val day = item
            val id = day.id
            val state = day.status
            SectionTitle(item.customer)
            if (expanded != id) {
                Text(day.diet + " · " + day.kcal + " kcal")
                InfoRow("Status dostawy", if (state == "LOCKED") "Zaplanowana · termin zmian minął" else statusLabel(state))
                DeliveryAddress(item.address)
            }
            OutlinedButton(onClick = { expanded = if (expanded == id) null else id }) {
                Text(if (expanded == id) "Zwiń szczegóły dostawy" else "Szczegóły dostawy")
            }
            if (expanded == id) {
                val path = "admin/deliveries/$id"
                AccountSection(model.delivery, path) { detail ->
                    DeliverySnapshot(detail) {
                        if (detail.pendingId != null) Text("Zmiana tej dostawy oczekuje na dopłatę.")
                    }
                }
            }
            TextButton(onClick = { openOrder(day.orderId) }) {
                Text("Zamówienie " + item.number)
            }
            HorizontalDivider()
        }
    }
}
