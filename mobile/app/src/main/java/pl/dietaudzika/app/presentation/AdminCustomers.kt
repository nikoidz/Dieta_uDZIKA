package pl.dietaudzika.app.presentation

import android.net.Uri
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice

@Composable
internal fun AdminCustomers(open: (String) -> Unit) {
    val model: AdminViewModel = hiltViewModel()
    var search by rememberSaveable { mutableStateOf("") }
    var applied by rememberSaveable { mutableStateOf("") }
    var revision by rememberSaveable { mutableIntStateOf(0) }
    Heading("Klienci")
    OutlinedTextField(search, { search = it.take(200) }, Modifier.fillMaxWidth(), singleLine = true,
        label = { Text("Imię i nazwisko lub e-mail") })
    Primary("Szukaj klientów") { applied = search.trim(); revision++ }
    if (applied.isNotEmpty()) {
        Text("Wyniki dla „$applied”")
        TextButton(onClick = { search = ""; applied = ""; revision++ }) { Text("Pokaż wszystkich klientów") }
    }
    val path = if (applied.isEmpty()) "admin/users" else "admin/users?q=" + Uri.encode(applied)
    key(path, revision) {
        HistoryEntries(model.customers, path, if (applied.isEmpty()) "Brak zarejestrowanych klientów." else "Brak klientów pasujących do wyszukiwania.") { row ->
            val user = row
            SectionTitle(user.name)
            Text(user.email)
            InfoRow("Opłacone zamówienia", row.paid.toString())
            OutlinedButton(onClick = { open(user.id) }) { Text("Szczegóły klienta") }
            HorizontalDivider()
        }
    }
}

@Composable
internal fun AdminCustomerDetails(id: String, openOrder: (String) -> Unit) {
    val model: AdminViewModel = hiltViewModel()
    var revision by rememberSaveable(id) { mutableIntStateOf(0) }
    Heading("Szczegóły klienta")
    TextButton(onClick = { revision++ }) { Text("Odśwież dane klienta") }
    val path = "admin/users/$id"
    AccountSection(model.customer, path, revision) { report ->
        val user = report.user
        val stats = report
        SectionTitle(user.name)
        Text(user.email)
        InfoRow("Data rejestracji", timeLabel(user.created))
        InfoRow("Stan konta", when (user.status) {
            "ACTIVE" -> "Aktywne"
            "UNVERIFIED" -> "Oczekuje na weryfikację"
            else -> "Nieznany"
        })
        SectionTitle("Zakupy i dostawy")
        InfoRow("Opłacone zamówienia", user.paid.toString())
        InfoRow("Ponowne zamówienia", stats.repeats.toString())
        InfoRow("Przedłużenia z linku w e-mailu", stats.linkRenewals.toString())
        InfoRow("Zakupy z rabatem za przedłużenie", stats.discounted.toString())
        if (stats.unknown > 0) {
            InfoRow("Starsze przedłużenia bez informacji o źródle", stats.unknown.toString())
        }
        InfoRow("Zamówione dostawy łącznie", stats.ordered.toString())
        InfoRow("Zaplanowane", stats.scheduled.toString())
        InfoRow("Zrealizowane", stats.completed.toString())
        InfoRow("Anulowane", stats.cancelled.toString())
        InfoRow("Najczęściej wybierana dieta", stats.favorite ?: "Brak opłaconych zamówień")
        SectionTitle("Rozliczenia")
        InfoRow("Zweryfikowane wpłaty i dopłaty P24 Sandbox", formattedPrice(stats.spent))
        if (stats.demo > 0) InfoRow("Wpłaty demonstracyjne", formattedPrice(stats.demo))
        InfoRow("Dostępne punkty", formattedPoints(report.available))
        SectionTitle("Historia zamówień")
        HistoryEntries(model.orders, "admin/orders?user_id=" + Uri.encode(id), "Klient nie ma jeszcze zamówień.") {
            AdminOrderRow(it, openOrder)
        }
    }
}
