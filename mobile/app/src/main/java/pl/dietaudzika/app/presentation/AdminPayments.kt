package pl.dietaudzika.app.presentation

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import pl.dietaudzika.app.core.formattedPrice
import pl.dietaudzika.app.core.warsawToday
import pl.dietaudzika.app.domain.ReviewedPayment

@Composable
internal fun AdminPayments(openOrder: (String) -> Unit) {
    val model: AdminViewModel = hiltViewModel()
    val today = remember { warsawToday().toString() }
    var start by rememberSaveable { mutableStateOf(today) }
    var end by rememberSaveable { mutableStateOf(today) }
    var revision by rememberSaveable { mutableIntStateOf(0) }

    Heading("Płatności i dopłaty")
    ReportPeriod(today, "Dzień utworzenia próby") { first, last ->
        start = first; end = last; revision++
    }
    SectionTitle(if (start == end) dayDate(start) else dayDate(start) + " – " + dayDate(end))
    TextButton(onClick = { revision++ }) { Text("Odśwież płatności") }
    key(revision) {
        HistoryEntries(model.payments, "admin/payments?from=$start&to=$end",
            "Brak prób płatności w wybranym okresie.") { attempt ->
            SectionTitle("Zamówienie " + attempt.number)
            PaymentAttempt(model, attempt)
            Text("ID płatności: " + attempt.id)
            OutlinedButton(onClick = { openOrder(attempt.orderId) }) { Text("Szczegóły zamówienia") }
            HorizontalDivider()
        }
    }
}

@Composable
internal fun PaymentAttempt(model: AdminViewModel, attempt: pl.dietaudzika.app.domain.AdminPayment) {
    val payment = attempt
    val title = if (!attempt.modification) "Wpłata za zamówienie" else "Dopłata za zmianę"
    InfoRow(title, formattedPrice(payment.amount))
    Text(timeLabel(attempt.created) + " · " + statusLabel(payment.status))
    Text(when (val provider = attempt.provider) {
        "DEMO" -> "Płatność demonstracyjna"
        "P24_SANDBOX" -> "Przelewy24 Sandbox"
        else -> provider
    })
    if (attempt.provider != "P24_SANDBOX") return
    val owner by model.sessionId.collectAsStateWithLifecycle()
    val login = owner ?: return
    val result by model.returnState.collectAsStateWithLifecycle()
    val id = payment.id
    val operation = result?.takeIf { it.owner == login }
    if (operation?.id == id) {
        if (operation.busy) Text("Sprawdzanie zwrotu…")
        else Text(operation.message)
    }
    if (payment.status != "REVIEW") return
    var asking by remember(id) { mutableStateOf(false) }
    OutlinedButton(enabled = operation?.busy != true, onClick = { asking = true }) {
        Text("Sprawdź zwrot w sandboxie")
    }
    if (asking) AlertDialog(
        onDismissRequest = { asking = false },
        title = { Text("Sprawdzić zwrot ${formattedPrice(payment.amount)}?") },
        text = {
            Text("Zamówienie ${attempt.number}. Serwer sprawdzi zwrot u operatora i po potwierdzeniu zamknie sprawę. Ta czynność nie zleca zwrotu pieniędzy.")
        },
        dismissButton = { TextButton(onClick = { asking = false }) { Text("Wróć") } },
        confirmButton = {
            TextButton(enabled = operation?.busy != true, onClick = {
                asking = false
                model.confirmReturn(login, ReviewedPayment(id, payment.amount, payment.currency))
            }) { Text("Sprawdź i zapisz wynik") }
        }
    )
}
