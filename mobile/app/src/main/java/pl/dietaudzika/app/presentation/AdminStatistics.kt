package pl.dietaudzika.app.presentation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.domain.AdminHome
import pl.dietaudzika.app.domain.SalesSummary

@Composable
internal fun AdminStatistics(model: AccountViewModel, home: AdminHome) {
    StatsCard("Konta i zamówienia") {
        InfoRow("Zarejestrowani użytkownicy", home.registered.toString())
        InfoRow("Zweryfikowani użytkownicy", home.verified.toString())
        InfoRow("Zarejestrowani klienci", home.customers.toString())
        InfoRow("Klienci z aktywnym zamówieniem", home.activeCustomers.toString())
        InfoRow("Aktywne zamówienia", home.activeOrders.toString())
    }
    StatsCard("Dostawy") {
        InfoRow("Dziś · " + dateLabel(home.date), home.today.toString())
        InfoRow("Jutro · " + dateLabel(home.date.plusDays(1)), home.tomorrow.toString())
        InfoRow("Zaplanowane po dzisiejszym dniu", home.future.toString())
        InfoRow("Anulowane od początku", home.cancelled.toString())
    }

    var start by rememberSaveable { mutableStateOf(home.date.withDayOfMonth(1).toString()) }
    var end by rememberSaveable { mutableStateOf(home.date.toString()) }
    var appliedStart by rememberSaveable { mutableStateOf("") }
    var appliedEnd by rememberSaveable { mutableStateOf("") }
    var editing by rememberSaveable { mutableStateOf(false) }
    SectionTitle("Sprzedaż i powroty klientów")
    Text(if (appliedStart.isEmpty()) "Cały okres" else dayDate(appliedStart) + " – " + dayDate(appliedEnd))
    OutlinedButton(onClick = { editing = !editing }) { Text(if (editing) "Ukryj wybór dat" else "Wybierz okres") }
    if (editing) {
        ReportDateFilter("Od", start, clearable = false) { start = it }
        ReportDateFilter("Do", end, clearable = false) { end = it }
        if (start > end) Text("Data końcowa musi przypadać w dniu początkowym lub później.")
        Primary("Zastosuj okres", start <= end) { appliedStart = start; appliedEnd = end; editing = false }
    }
    if (appliedStart.isEmpty()) SalesCards(home.sales) else {
        TextButton(onClick = { appliedStart = ""; appliedEnd = ""; editing = false }) { Text("Pokaż cały okres") }
        AccountSection(model.sales, appliedStart to appliedEnd) { SalesCards(it) }
    }
}

@Composable
private fun SalesCards(sales: SalesSummary) {
    StatsCard("Zakupy") {
        InfoRow("Opłacone zamówienia", sales.paid.toString())
        InfoRow("Ponowne zamówienia", sales.repeats.toString())
        InfoRow("Powracający klienci", sales.returning.toString())
        sales.linkRenewals?.let { InfoRow("Opłacone przedłużenia z linku", it.toString()) }
        sales.discountedRenewals?.let { InfoRow("Zakupy z rabatem za przedłużenie", it.toString()) }
    }
    StatsCard("Rozliczenia") {
        InfoRow("Rozliczone wpłaty łącznie", formattedPrice(sales.verifiedPayments))
        InfoRow("Wpłaty P24 Sandbox", formattedPrice(sales.sandbox))
        InfoRow("W tym dopłaty do zmian", formattedPrice(sales.surcharges))
        InfoRow("Wykorzystane punkty", formattedPoints(sales.points) + " · " + formattedPrice(sales.points))
        if (sales.demo > 0) InfoRow("Wpłaty demonstracyjne", formattedPrice(sales.demo))
    }
    StatsCard("Najpopularniejsze diety") {
        if (sales.diets.isEmpty()) Text("Brak opłaconych zamówień w tym okresie.")
        else {
            Text("Liczba opłaconych zamówień", style = MaterialTheme.typography.labelLarge)
            val largest = sales.diets.maxOf { it.orders }.coerceAtLeast(1)
            sales.diets.forEach { diet ->
                InfoRow(diet.name, diet.orders.toString())
                Box(Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp))
                    .background(MaterialTheme.colorScheme.surfaceVariant)) {
                    Box(Modifier.fillMaxHeight().fillMaxWidth(diet.orders.toFloat() / largest)
                        .background(MaterialTheme.colorScheme.primary))
                }
            }
        }
    }
}

@Composable
private fun StatsCard(title: String, content: @Composable ColumnScope.() -> Unit) {
    OutlinedCard(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            content()
        }
    }
}
