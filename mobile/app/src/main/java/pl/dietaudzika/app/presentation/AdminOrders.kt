package pl.dietaudzika.app.presentation

import android.app.DatePickerDialog
import android.net.Uri
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import java.time.LocalDate
import pl.dietaudzika.app.core.formattedPoints
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.core.warsawToday

@Composable
internal fun AdminOrders(open: (String) -> Unit) {
    val model: AdminViewModel = hiltViewModel()
    var number by rememberSaveable { mutableStateOf("") }
    var city by rememberSaveable { mutableStateOf("") }
    var diet by rememberSaveable { mutableStateOf("") }
    var status by rememberSaveable { mutableStateOf("") }
    var start by rememberSaveable { mutableStateOf("") }
    var end by rememberSaveable { mutableStateOf("") }
    var query by rememberSaveable { mutableStateOf("") }
    var editing by rememberSaveable { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var revision by rememberSaveable { mutableIntStateOf(0) }

    Heading("Zamówienia klientów")
    OutlinedButton(onClick = { editing = !editing }) {
        Text(if (editing) "Ukryj filtry" else if (query.isEmpty()) "Wyszukaj lub filtruj" else "Zmień filtry")
    }
    if (editing) {
        OutlinedTextField(number, { number = it.take(100) }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text("Numer zamówienia lub jego fragment") })
        OutlinedTextField(diet, { diet = it.take(200) }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text("Nazwa diety") })
        OutlinedTextField(city, { city = it.take(200) }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text("Miasto dostawy") })
        Box {
            OutlinedButton(onClick = { menu = true }) { Text("Status: " + if (status.isEmpty()) "Wszystkie" else statusLabel(status)) }
            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                listOf("", "ACTIVE", "PAID", "COMPLETED", "CANCELLED", "PENDING_PAYMENT", "EXPIRED").forEach { value ->
                    DropdownMenuItem(text = { Text(if (value.isEmpty()) "Wszystkie" else statusLabel(value)) },
                        onClick = { status = value; menu = false })
                }
            }
        }
        ReportDateFilter("Dostawa od", start) { start = it }
        ReportDateFilter("Dostawa do", end) { end = it }
        val ordered = start.isBlank() || end.isBlank() || start <= end
        if (!ordered) Text("Data końcowa musi przypadać w dniu początkowym lub później.")
        Primary("Zastosuj filtry", ordered) {
            val builder = Uri.Builder()
            listOf("number" to number, "city" to city, "diet" to diet, "status" to status,
                "from" to start, "to" to end).forEach { (key, value) ->
                if (value.isNotBlank()) builder.appendQueryParameter(key, value.trim())
            }
            query = builder.build().encodedQuery.orEmpty()
            revision++
            editing = false
        }
        TextButton(onClick = {
            number = ""; city = ""; diet = ""; status = ""; start = ""; end = ""; query = ""
            revision++; editing = false
        }) { Text("Wyczyść wszystkie filtry") }
    }
    val path = if (query.isEmpty()) "admin/orders" else "admin/orders?$query"
    if (!editing && query.isNotEmpty()) {
        val params = Uri.parse("?$query")
        val labels = mapOf("number" to "Numer", "city" to "Miasto", "diet" to "Dieta",
            "status" to "Status", "from" to "Od", "to" to "Do")
        Text(params.queryParameterNames.joinToString(" · ") { name ->
            val value = params.getQueryParameter(name).orEmpty()
            "${labels[name]}: " + when (name) {
                "status" -> statusLabel(value)
                "from", "to" -> dayDate(value)
                else -> value
            }
        })
    }
    TextButton(onClick = { revision++ }) { Text("Odśwież zamówienia") }
    key(revision, path) {
        HistoryEntries(model.orders, path, "Brak zamówień spełniających wybrane kryteria.") { item ->
            AdminOrderRow(item, open)
        }
    }
}

@Composable
internal fun AdminOrderRow(item: pl.dietaudzika.app.domain.ManagedOrder, open: (String) -> Unit) {
    val order = item.order
    SectionTitle(order.number)
    Text(item.name)
    Text(order.diet + " · ${order.kcal} kcal")
    InfoRow("Data zamówienia", timeLabel(order.created))
    InfoRow("Status", statusLabel(order.status))
    OutlinedButton(onClick = { open(order.id) }) { Text("Szczegóły zamówienia") }
    HorizontalDivider()
}

@Composable
internal fun ReportDateFilter(label: String, value: String, clearable: Boolean = true, select: (String) -> Unit) {
    val context = LocalContext.current
    OutlinedButton(onClick = {
        val initial = if (value.isEmpty()) warsawToday() else LocalDate.parse(value)
        DatePickerDialog(context, { _, y, m, d -> select(LocalDate.of(y, m + 1, d).toString()) },
            initial.year, initial.monthValue - 1, initial.dayOfMonth).show()
    }) { Text("$label: " + if (value.isEmpty()) "Dowolna data" else dayDate(value)) }
    if (clearable && value.isNotEmpty()) TextButton(onClick = { select("") }) { Text("Usuń ograniczenie „$label”") }
}

@Composable
internal fun AdminOrderDetails(id: String) {
    val model: AdminViewModel = hiltViewModel()
    var cursors by rememberSaveable(id) { mutableStateOf<List<String>>(arrayListOf()) }
    var expanded by rememberSaveable(id) { mutableStateOf<String?>(null) }
    var revision by remember { mutableIntStateOf(0) }
    val position = cursors.lastOrNull()
    val path = "admin/orders/$id?days_limit=7" + (position?.let { "&days_cursor=" + Uri.encode(it) } ?: "")
    Heading("Szczegóły zamówienia")
    TextButton(onClick = { cursors = arrayListOf(); expanded = null; revision++ }) { Text("Odśwież szczegóły") }
    AccountSection(model.order, path, revision) { report ->
        val customer = report.customer
        val order = customer.order
        SectionTitle(order.number)
        Text(customer.name)
        customer.email?.let { Text(it) }
        Text(order.diet + " · ${order.kcal} kcal")
        InfoRow("Data zamówienia", timeLabel(order.created))
        InfoRow("Status zamówienia", statusLabel(order.status))
        InfoRow("Zamówione dni", report.count.toString())
        InfoRow("Cena po rabacie", formattedPrice(report.net))
        InfoRow("Punkty przy zakupie", formattedPoints(report.points))
        if (report.paid != null) InfoRow("Opłacono", timeLabel(report.paid))
        SectionTitle("Płatności i dopłaty")
        val payments = report.payments
        if (payments.isEmpty()) Text(if (report.paid != null && report.payable == 0L)
            "Zamówienie opłacono punktami." else "Brak prób płatności.")
        payments.forEach { PaymentAttempt(model, it) }
        SectionTitle("Terminy dostaw")
        val days = report.days
        if (days.isEmpty()) Text("Brak dostaw na tej stronie.")
        days.forEach { detail ->
            val day = detail.day
            val dayId = day.id
            OutlinedButton(onClick = { expanded = if (expanded == dayId) null else dayId }) {
                Text(dayDate(day.date) + " · " + statusLabel(day.status))
            }
            if (expanded == dayId) {
                DeliverySnapshot(detail) {
                    if (detail.pendingId != null) Text("Zmiana tej dostawy oczekuje na dopłatę.")
                }
            }
        }
        if (position != null) OutlinedButton(onClick = {
            expanded = null; cursors = ArrayList(cursors.dropLast(1))
        }) { Text("Poprzednie terminy") }
        if (report.next != null && report.next !in cursors) OutlinedButton(onClick = {
            expanded = null; cursors = ArrayList(cursors + report.next)
        }) { Text("Następne terminy") }
    }
}
